"""Direct OpenVoice V2 timbre conversion from audio to audio."""
from pathlib import Path
import json
import os
import time

from . import models, worker


def convert(source: Path, reference: Path, output: Path, device, progress, cancel):
    snapshot = models.snapshot("openvoice")
    if not snapshot.info()["installed"]:
        raise ValueError("Installare OpenVoice V2 in Modelli AI")
    snapshot.run("verify", progress=lambda value: progress(value * .08), cancel=cancel)
    return worker.run(_convert, (source, reference, output, snapshot.directory(), device), progress, cancel)


def _convert(source, reference, output, folder, device, progress):
    import numpy as np
    import torch

    from . import audio
    from .vendor.openvoice.mel_processing import spectrogram_torch
    from .vendor.openvoice.models import SynthesizerTrn

    started = time.perf_counter()
    torch.set_num_threads(min(8, os.cpu_count() or 1))
    if device == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA non disponibile. Selezionare CPU.")
    config = json.loads((folder / "config.json").read_text("utf-8"))
    data = config["data"]
    rate, hop = data["sampling_rate"], data["hop_length"]
    src, _ = audio.read_audio(source, rate)
    ref, _ = audio.read_audio(reference, rate)
    for signal in (src, ref):
        audio._signal(signal)
        if len(signal) < rate:
            raise ValueError("Servono almeno 1 secondo di audio sorgente e di riferimento")
    model = SynthesizerTrn(0, data["filter_length"] // 2 + 1,
                          n_speakers=data["n_speakers"], **config["model"])
    state = torch.load(folder / "checkpoint.pth", map_location="cpu", weights_only=True)
    model.load_state_dict(state["model"], strict=True)
    del state
    model.eval().to(device)
    progress(25)

    def spectrum(signal):
        tensor = torch.from_numpy(np.ascontiguousarray(signal, dtype=np.float32)).unsqueeze(0).to(device)
        return spectrogram_torch(tensor, data["filter_length"], rate, hop, data["win_length"], center=False)

    def embedding(signal):
        signal = audio.trim_silence(signal, rate)
        size = 5 * rate
        starts = np.linspace(0, max(0, len(signal) - size), num=min(5, max(1, len(signal) // size + 1)), dtype=int)
        encodings = []
        for offset in starts:
            clip = signal[offset:offset + size]
            if np.ptp(clip) > .005 and np.sqrt(np.mean(clip ** 2)) > .002:
                encodings.append(model.ref_enc(spectrum(clip).transpose(1, 2)).unsqueeze(-1))
        if not encodings:
            raise ValueError("Aggiungere un campione di parlato con volume sufficiente")
        return torch.stack(encodings).mean(0)

    with torch.inference_mode():
        src_voice = embedding(src)
        target_voice = embedding(ref)
        progress(35)
        block = hop * 1024
        overlap = hop * 16
        converted = np.zeros_like(src)
        for offset in range(0, len(src), block):
            left = max(0, offset - overlap)
            right = min(len(src), offset + block + overlap)
            clip = src[left:right]
            padded = np.pad(clip, (0, (-len(clip)) % hop))
            spec = spectrum(padded)
            lengths = torch.as_tensor([spec.size(-1)], device=device)
            result = model.voice_conversion(spec, lengths, sid_src=src_voice, sid_tgt=target_voice, tau=.3)[0]
            samples = result[0, 0].cpu().numpy()[:len(clip)]
            if len(samples) != len(clip) or not np.isfinite(samples).all():
                raise RuntimeError("Il motore ha prodotto un segmento non valido")
            # Crossfade the two views of the same input time interval.
            mix_end = min(offset + overlap, right)
            if offset:
                crossfade = np.linspace(0, 1, mix_end - left, dtype=np.float32)
                converted[left:mix_end] *= 1 - crossfade
                converted[left:mix_end] += samples[:mix_end - left] * crossfade
            else:
                mix_end = 0
            converted[mix_end:right] = samples[mix_end-left:]
            progress(35 + 60 * min(offset + block, len(src)) / len(src))
    stats = audio.export_audio(converted, rate, output)
    elapsed = time.perf_counter() - started
    return dict(stats, device=device, seconds=elapsed, rtf=elapsed / stats["duration"],
                source_duration=len(src) / rate)
