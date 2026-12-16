"""One disposable, network-restricted inference process. No torch import in the API."""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import secrets
import sys
import tempfile
import time
import traceback
from pathlib import Path

from . import models

CAPABILITIES = ("tts", "design", "clone", "cross_lingual", "style", "continuation", "stream")
LANGUAGES = ("it", "en")


def restrict_network(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto"}:
        raise PermissionError("Inferenza offline: tentativo di rete bloccato")


def offline():
    base = models.ROOT / ".cache"
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      DO_NOT_TRACK="1", HF_HOME=str(base / "hf"), TORCH_HOME=str(base / "torch"),
                      NUMBA_CACHE_DIR=str(base / "numba"), TOKENIZERS_PARALLELISM="false")
    sys.addaudithook(restrict_network)


def load_model(folder: Path, precision: str, device: str):
    import torch
    from voxcpm.model.voxcpm2 import VoxCPM2Model
    if device == "cuda":
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA non disponibile. Eseguire Diagnostics.cmd.")
        if precision == "bf16" and not torch.cuda.is_bf16_supported():
            raise ValueError("BF16 non disponibile")
        torch.cuda.reset_peak_memory_stats()
    elif precision != "fp32":
        raise ValueError("La modalità CPU richiede fp32")
    torch.set_num_threads(min(8, os.cpu_count() or 1))
    # Apply precision at construction so the KV cache and activations match.
    # The upstream loader uses a file-relative config. Never modify the snapshot.
    if precision == "bf16":
        return VoxCPM2Model.from_local(str(folder), optimize=False, device=device)
    import shutil
    cache_dir = models.ROOT / ".cache"
    cache_dir.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache_dir) as tmp:
        for name in models.FILES:
            if name == "config.json":
                config = json.loads((folder / name).read_text("utf-8"))
                config["dtype"] = {"fp32": "float32", "fp16": "float16"}[precision]
                (Path(tmp) / name).write_text(json.dumps(config), "utf-8")
            elif not name.endswith(".py"):
                shutil.copyfile(folder / name, Path(tmp) / name)
        return VoxCPM2Model.from_local(tmp, optimize=False, device=device)


def worker(conn, folder, precision, device):
    offline()
    try:
        import psutil
        import torch
        import numpy as np
        import soundfile as sf
        from . import audio
        from functools import lru_cache

        net = load_model(folder, precision, device)
        rate = net.sample_rate
        process = psutil.Process()
        conn.send(("ready", rate))

        @lru_cache(maxsize=8)
        def cache(reference, transcript):
            if not reference:
                return None
            return net.build_prompt_cache(reference_wav_path=reference,
                                          prompt_wav_path=reference if transcript else None,
                                          prompt_text=transcript or None)

        while True:
            req = conn.recv()
            start = time.perf_counter()
            if device == "cuda":
                torch.cuda.reset_peak_memory_stats()
            torch.manual_seed(req["seed"])
            segments = audio.split_text(req["text"])
            style = " ".join(req["style"].replace("(", "").replace(")", "").split())
            reference = req.get("reference")
            prompt = cache(reference, req.get("transcript"))
            waves = []
            trace = [] if req.get("trace_text") else None
            for index, sentence in enumerate(segments):
                target = f"({style}){sentence}" if style else sentence
                if trace is not None:
                    conditioning = (prompt or {}).get("prompt_text", "") + target
                    trace.append(dict(target=target, target_ids=net.text_tokenizer(target),
                                      conditioning=conditioning, conditioning_ids=net.text_tokenizer(conditioning)))
                args = dict(target_text=target, prompt_cache=prompt, cfg_value=req["cfg"],
                            inference_timesteps=req["steps"])
                if req.get("stream"):
                    frames = []
                    for block, _, _ in net.generate_with_prompt_cache_streaming(**args):
                        frame = block.float().cpu().numpy().reshape(-1)
                        conn.send(("frame", frame.tobytes()))
                        frames.append(frame)
                    wave = np.concatenate(frames)
                else:
                    block, _, _ = net.generate_with_prompt_cache(**args, retry_badcase=True)
                    wave = block.float().cpu().numpy().reshape(-1)
                if not np.isfinite(wave).all() or np.ptp(wave) < 1e-4:
                    raise RuntimeError("Audio non valido, provare BF16 o un altro seed.")
                waves.append(wave)
                conn.send(("progress", (index + 1) / len(segments)))
                # Anchor the identity of a new voice to its first sentence.
                if index == 0 and not reference and len(segments) > 1:
                    with tempfile.TemporaryDirectory() as work:
                        anchor = Path(work) / "anchor.wav"
                        sf.write(anchor, wave[:rate * 10], rate)
                        prompt = net.build_prompt_cache(reference_wav_path=str(anchor))
            mixed = audio.join_segments(waves, rate, audio.punctuation_pauses(segments))
            seconds = time.perf_counter() - start
            stats = audio.export_audio(mixed, rate, req["output"])
            mem = process.memory_info()
            stats.update(seconds=seconds, rtf=seconds / stats["duration"], seed=req["seed"],
                         segments=len(segments), device=device, precision=precision,
                         peak_vram=torch.cuda.max_memory_allocated() / 2**20 if device == "cuda" else 0,
                         peak_ram=getattr(mem, "peak_wset", mem.rss) / 2**20)
            if trace is not None:
                stats["text_trace"] = trace
            conn.send(("done", stats))
            del waves, mixed, prompt
    except EOFError:
        pass
    except BaseException as exc:
        traceback.print_exc()
        conn.send(("error", f"{type(exc).__name__}: {exc}"))
    finally:
        conn.close()


class Engine:
    process = None
    loaded = None
    key = None

    def unload(self):
        if self.process is not None:
            self.pipe.close()
            self.process.join(.25)
            if self.process.is_alive():
                self.process.terminate()
                self.process.join(5)
            self.process = None
        self.loaded = self.key = None

    def _read(self, cancel):
        while not cancel.is_set():
            if self.pipe.poll(.1):
                try:
                    event, value = self.pipe.recv()
                except EOFError:
                    break
                if event == "error":
                    raise RuntimeError(value)
                return event, value
            if not self.process.is_alive():
                break
        if cancel.is_set():
            raise InterruptedError()
        raise RuntimeError("Processo di inferenza interrotto. Verificare memoria, driver e log.")

    def load(self, req, cancel):
        key = (models.directory(), req.get("precision", "bf16"), req.get("device", "cuda"))
        if self.key == key and self.process.is_alive():
            return 0
        self.unload()
        start = time.perf_counter()
        if not models.info()["installed"]:
            raise ValueError("Installare o verificare VoxCPM2 in Modelli AI.")
        models.run("verify", None, lambda _: None, cancel)
        ctx = mp.get_context("spawn")
        self.pipe, remote = ctx.Pipe()
        self.process = ctx.Process(target=worker, args=(remote, *key), daemon=True)
        self.process.start()
        remote.close()
        try:
            event, self.rate = self._read(cancel)
            if event != "ready":
                raise RuntimeError("Risposta worker inattesa")
        except Exception:
            self.unload()
            raise
        self.loaded, self.key = models.ID, key
        return time.perf_counter() - start

    def render(self, req, progress, cancel, frame=None):
        load_seconds = self.load(req, cancel)
        try:
            self.pipe.send(dict(req, stream=frame is not None,
                                seed=req.get("seed") if req.get("seed") is not None else secrets.randbits(31)))
            while True:
                event, value = self._read(cancel)
                if event == "progress":
                    progress(value)
                if event == "frame":
                    frame(value)
                if event == "done":
                    return dict(value, load_seconds=load_seconds)
        except Exception:
            self.unload()
            raise
