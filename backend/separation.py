"""Three-stem dialogue, music and sound-effects separation."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import time

from . import audio, models, worker


STEMS = ("speech", "music", "sfx")
RATE = 48000


def separate(path, destination, device, progress, cancel):
    model = models.snapshot("bandit")
    if not model.info()["installed"]:
        raise ValueError("Installare BandIt v2 in Modelli AI")
    model.run("verify", progress=lambda value: progress(value * .1), cancel=cancel)
    return worker.run(_separate, (path, destination, model.directory(), device), progress, cancel)


def read_stereo(path, rate=RATE):
    import numpy as np
    import soundfile as sf
    from math import gcd
    from scipy.signal import resample_poly

    try:
        # Keep the existing decoder whitelist for untrusted or video containers.
        if Path(path).suffix.lower() not in {".wav", ".ogg", ".mp3", ".flac"}:
            raise sf.SoundFileError("Serve il decoder FFmpeg")
        samples, sr = sf.read(path, dtype="float32", always_2d=True)
        if samples.shape[1] > 2:
            raise sf.SoundFileError("Serve il downmix FFmpeg")
    except sf.SoundFileError:
        with TemporaryDirectory() as work:
            wav = Path(work) / "stereo.wav"
            audio._ffmpeg(["-protocol_whitelist", "file", "-format_whitelist", audio._DEMUXERS,
                           "-i", str(path), "-map", "0:a:0", "-vn", "-sn", "-dn", "-map_metadata", "-1",
                           "-c:a", "pcm_f32le", "-ac", "2", "-ar", str(rate), "-rf64", "auto", str(wav)])
            samples, sr = sf.read(wav, dtype="float32", always_2d=True)
    if not len(samples) or not np.isfinite(samples).all():
        raise ValueError("Audio non valido")
    if sr != rate:
        divisor = gcd(sr, rate)
        samples = resample_poly(samples, rate // divisor, sr // divisor, axis=0).astype(np.float32)
    return samples


def write_track(path, samples, rate=RATE):
    import numpy as np
    import soundfile as sf

    # Apply one gain factor across channels to preserve the stereo image.
    peak = float(np.abs(samples).max())
    if not np.isfinite(peak):
        raise ValueError("Traccia non valida")
    if peak > .999:
        samples = samples * (.999 / peak)
        peak = .999
    sf.write(path, samples, rate, subtype="PCM_24")
    return dict(duration=len(samples) / rate, sample_rate=rate, format="wav",
                bytes=path.stat().st_size, channels=samples.shape[1],
                peak_db=20 * np.log10(max(peak, 1e-10)))


def _separate(path, destination, folder, device, progress):
    import numpy as np
    import torch
    import yaml

    from .vendor.bandit.bandit import Bandit

    started = time.perf_counter()
    if device == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA non disponibile. Selezionare CPU.")
    torch.set_num_threads(min(8, os.cpu_count() or 1))
    settings = yaml.safe_load((Path(__file__).with_name("vendor") / "bandit" / "config.yaml").read_text("utf-8"))
    model = Bandit(stems=list(STEMS), fs=RATE, **settings["kwargs"])
    snapshot = torch.load(folder / "checkpoint-multi.ckpt", map_location="cpu", weights_only=True, mmap=True)
    prefix = "model."
    state = {key[len(prefix):]: tensor for key, tensor in snapshot["state_dict"].items() if key.startswith(prefix)}
    model.load_state_dict(state, strict=True)
    del snapshot, state
    model.eval().to(device)
    progress(20)
    signal = read_stereo(path)
    if float(np.abs(signal).max()) < 1e-5:
        raise ValueError("Il file contiene solo silenzio")
    total, channels = signal.shape
    chunk = 8 * RATE
    hop = 4 * RATE
    result = {stem: np.zeros_like(signal) for stem in STEMS}
    weights = np.zeros(total, dtype=np.float32)
    window = np.hanning(chunk).astype(np.float32)
    starts = range(-hop, total, hop)
    with torch.inference_mode():
        for index, start in enumerate(starts, 1):
            left, right = max(0, start), min(total, start + chunk)
            valid = slice(left - start, right - start)
            frame = np.zeros((chunk, channels), dtype=np.float32)
            frame[valid] = signal[left:right]
            weight = window[valid]
            weights[left:right] += weight
            # The upstream model operates on one channel at a time.
            for channel in range(channels):
                mixture = torch.from_numpy(frame[:, channel].copy()).reshape(1, 1, -1).to(device)
                estimates = model({"mixture": {"audio": mixture}})["estimates"]
                for stem in STEMS:
                    track = estimates[stem]["audio"][0, 0].cpu().numpy()
                    result[stem][left:right, channel] += track[valid] * weight
            progress(20 + 76 * index / len(starts))
    stats = {}
    elapsed = time.perf_counter() - started
    for stem in STEMS:
        samples = result.pop(stem) / np.maximum(weights[:, None], 1e-6)
        stats[stem] = write_track(destination / (stem + ".wav"), samples)
    return dict(device=device, seconds=elapsed, stems=stats)
