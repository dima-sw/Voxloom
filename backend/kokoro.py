"""Keep a verified ONNX snapshot in the isolated Kokoro process."""
from __future__ import annotations

import json
import queue
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import suppress
from pathlib import Path

import numpy as np

from . import audio, models
from .engine import Engine

VOICES = {"it": ("if_sara", "im_nicola"), "en": ("af_heart", "am_michael")}


def select_voice(req):
    language = req["language"]
    if language not in VOICES:
        raise ValueError("Kokoro richiede una lingua esplicita, italiano o inglese")
    voice = req.get("voice_id") or VOICES[language][0]
    if voice not in VOICES[language]:
        raise ValueError("La voce Kokoro selezionata non è disponibile per questa lingua")
    if (req.get("style") or req.get("seed") is not None or req.get("variants", 1) != 1
            or req.get("enhanced") or req.get("stream")
            or req.get("reference") or req.get("transcript")):
        raise ValueError("Kokoro supporta la sintesi con voci predefinite")
    return voice


class KokoroEngine:
    def __init__(self):
        self.process = None
        self.reader = None
        self.folder = None

    @property
    def loaded(self):
        if self.folder is not None and self.process is not None and self.process.poll() is None:
            return "kokoro"
        return None

    @staticmethod
    def _pump(output, responses):
        try:
            for line in output:
                responses.put(json.loads(line))
        except (OSError, ValueError):
            pass
        finally:
            responses.put(None)

    def _read(self, cancel):
        while not cancel.is_set():
            try:
                item = self.responses.get(timeout=.1)
            except queue.Empty:
                continue
            if item is None:
                raise RuntimeError("Il processo Kokoro si è chiuso. Consultare il log.")
            if item["event"] == "error":
                raise RuntimeError(item["detail"])
            return item
        raise InterruptedError()

    def unload(self):
        process, self.process = self.process, None
        self.folder = None
        if process is not None:
            with suppress(OSError):
                process.stdin.close()
            try:
                process.wait(timeout=.25)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            self.reader.join(timeout=5)
            process.stdout.close()
            self.reader = None

    def load(self, req, cancel):
        if cancel.is_set():
            raise InterruptedError()
        snapshot = models.snapshot("kokoro")
        folder = snapshot.directory()
        if not snapshot.info()["installed"]:
            self.unload()
            raise ValueError("Installare o verificare Kokoro in Modelli AI.")
        if self.folder == folder and self.loaded:
            return 0
        self.unload()
        start = time.perf_counter()
        executable = models.ROOT / ".runtime" / "kokoro"
        executable /= "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
        if not executable.is_file():
            raise ValueError("Ambiente Kokoro mancante. Eseguire Install.cmd.")
        snapshot.run("verify", cancel=cancel)
        self.responses = queue.Queue()
        self.process = subprocess.Popen(
            [str(executable), "-I", "-u", str(Path(__file__).with_name("kokoro_worker.py")), str(folder)],
            cwd=models.ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.reader = threading.Thread(target=self._pump, args=(self.process.stdout, self.responses), daemon=True)
        self.reader.start()
        try:
            if self._read(cancel)["event"] != "ready":
                raise RuntimeError("Risposta di avvio Kokoro inattesa")
        except Exception:
            self.unload()
            raise
        self.folder = folder
        return time.perf_counter() - start

    def render(self, req, progress, cancel, frame=None):
        voice = select_voice(req)
        if frame is not None:
            raise ValueError("Anteprima progressiva non disponibile con Kokoro")
        load_seconds = self.load(req, cancel)
        start = time.perf_counter()
        segments = audio.split_text(req["text"])
        output = Path(req["output"]).absolute()
        with tempfile.TemporaryDirectory(prefix="kokoro-", dir=output.parent) as spool:
            try:
                wire = {"voice": voice, "language": req["language"], "segments": segments, "directory": spool}
                self.process.stdin.write(json.dumps(wire, ensure_ascii=True) + "\n")
                self.process.stdin.flush()
                while True:
                    message = self._read(cancel)
                    if message["event"] == "done":
                        break
                    if message["event"] != "progress":
                        raise RuntimeError("Risposta Kokoro inattesa")
                    progress(message["completed"] / len(segments))
            except Exception:
                self.unload()
                raise
            waves = [np.load(Path(spool) / f"{index}.npy", allow_pickle=False)
                     for index in range(len(segments))]
            rate = message["sample_rate"]
            waveform = audio.join_segments(waves, rate, audio.punctuation_pauses(segments))
            seconds = time.perf_counter() - start
            stats = audio.export_audio(waveform, rate, output)
        return dict(stats, seconds=seconds, rtf=seconds / stats["duration"], seed=None,
                    load_seconds=load_seconds, segments=len(segments), device="cpu", precision="fp32",
                    peak_ram=message["peak_ram"], peak_vram=0)


class StudioEngine:
    """Only one synthesis worker may hold model weights at any time."""

    def __init__(self):
        self.engines = {"voxcpm2": Engine(), "kokoro": KokoroEngine()}
        self.current = None

    @property
    def loaded(self):
        return self.current.loaded if self.current else None

    def _select(self, req):
        next_engine = self.engines[req.get("model", "voxcpm2")]
        if self.current is not next_engine:
            self.unload()
            self.current = next_engine
        return next_engine

    def load(self, req, cancel):
        return self._select(req).load(req, cancel)

    def render(self, req, progress, cancel, frame=None):
        return self._select(req).render(req, progress, cancel, frame)

    def unload(self):
        if self.current:
            self.current.unload()
            self.current = None
