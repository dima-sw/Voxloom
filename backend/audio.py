"""Local, non-destructive audio processing. Times are seconds, gains are dB.

Generated audio and voice references are mono float32 at the declared rate.
Only operate on trusted local paths resolved by the caller. Client requests
never provide FFmpeg command lines or filters.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Iterable, Sequence

import imageio_ffmpeg
import numpy as np
import psutil
import soundfile as sf
from pydantic import BaseModel, ConfigDict, Field

_ABBREVIATION = re.compile(
    r"(?:^|\s|[(“\"])(?:sig(?:\.ra|g)?|dott(?:\.ssa)?|prof(?:\.ssa)?|ing|avv|"
    r"es|ecc|pag|art|n|nr|p\.es|dr|mr|mrs|ms|st|jr|sr|e\.g|i\.e|etc|vs|(?:[A-Z]\.)*[A-Z])\.$",
    re.IGNORECASE,
)


def split_text(text: str, max_chars: int = 240) -> list[str]:
    """Split Italian or English prose into model-sized blocks, with no total cap."""
    if max_chars < 1:
        raise ValueError("Dimensione del segmento non valida")
    if not text.strip():
        raise ValueError("Il testo è vuoto")
    output = []
    for paragraph in re.split(r"\n\s*\n", text):
        body = " ".join(paragraph.split())
        pos = 0
        while len(body) - pos > max_chars:
            window = body[pos:pos + max_chars + 1]
            sentence = clause = space = 0
            for match in re.finditer(r" ", window):
                space = match.start()
                before = window[max(0, space - 24):space].rstrip('”»\'")]}')
                if before.endswith((".", "!", "?", "…")) and not _ABBREVIATION.search(before):
                    sentence = space
                elif before.endswith((",", ":", ";", "—")):
                    clause = space
            cut = sentence or clause or space or max_chars
            output.append(body[pos:pos + cut])
            pos += cut
            if body[pos:pos + 1] == " ":
                pos += 1
        if pos < len(body):
            output.append(body[pos:])
    return output


def punctuation_pauses(chunks: Sequence[str]) -> list[float]:
    """Additional gap duration in seconds between adjacent phrases."""
    pauses = []
    for chunk in chunks[:-1]:
        token = chunk.rstrip(' ”»\'")]}')
        if token.endswith(("…", "...")):
            pauses.append(.34)
        elif token.endswith((".", "!", "?")):
            pauses.append(.22)
        elif token.endswith((";", ":")):
            pauses.append(.15)
        elif token.endswith(","):
            pauses.append(.10)
        else:
            pauses.append(.035)
    return pauses


def _rate(value: int) -> int:
    if not 8000 <= int(value) <= 384000 or int(value) != value:
        raise ValueError("Frequenza audio non valida")
    return int(value)


def _check_capacity(samples: int) -> None:
    # Keep room for input and output buffers. Reject sparse timelines before
    # NumPy commits RAM for a misplaced clip or a malformed pause.
    if samples * 8 > psutil.virtual_memory().available:
        raise ValueError("RAM insufficiente per questa durata audio")


def _mono(x: np.ndarray) -> np.ndarray:
    a = np.asarray(x, dtype=np.float32)
    if a.ndim == 2:
        a = a.ravel() if 1 in a.shape else a.mean(axis=1)
    if a.ndim != 1 or not a.size or not np.isfinite(a).all():
        raise ValueError("Audio vuoto o non valido")
    return a


def _signal(x: np.ndarray) -> np.ndarray:
    a = _mono(x)
    if np.ptp(a) <= 1e-5:
        raise ValueError("L'audio contiene solo silenzio o un segnale costante")
    return a


def resample(x: np.ndarray, sr: int, target: int) -> np.ndarray:
    sr, target = _rate(sr), _rate(target)
    x = _mono(x)
    if sr == target:
        return x
    from scipy.signal import resample_poly
    divisor = math.gcd(sr, target)
    return resample_poly(x, target // divisor, sr // divisor).astype(np.float32, copy=False)


def _db(amplitude: float) -> float:
    return 20 * math.log10(max(1e-6, float(amplitude)))


def _frames(x: np.ndarray, sr: int) -> tuple[np.ndarray, int]:
    hop = min(len(x), max(1, round(0.02 * _rate(sr))))
    # Reduce directly over non-overlapping frames, avoiding a padded waveform.
    frames = x[:len(x) // hop * hop].reshape(-1, hop)
    power = np.einsum("ij,ij->i", frames, frames, dtype=np.float64) / hop
    if len(x) % hop:
        power = np.append(power, np.mean(np.square(x[frames.size:], dtype=np.float64)))
    return np.sqrt(power), hop


def analyze(x: np.ndarray, sr: int) -> dict:
    """Estimate the noise floor from the quietest 10% of 20 ms frames.

    The proxy can include speech or digital silence. It is not a calibrated
    recording SNR. The returned values are finite and JSON serializable.
    """
    a = _mono(x)
    levels, _ = _frames(a, sr)
    floor, speech = np.percentile(levels, [10, 90])
    return {
        "duration": len(a) / sr,
        "sample_rate": int(sr),
        "peak_db": round(_db(np.max(np.abs(a))), 2),
        "rms_db": round(_db(np.sqrt(np.mean(levels ** 2))), 2),
        "noise_db": round(_db(floor), 2),
        "contrast_db": round(_db(speech) - _db(floor), 2),
        "clipped_pct": round(float(np.count_nonzero(np.abs(a) >= .9999) * 100 / len(a)), 4),
    }


def trim_silence(x: np.ndarray, sr: int, threshold_db: float = -48, pad: float = .05) -> np.ndarray:
    """Trim edges only. Keep pauses inside spoken phrases intact."""
    x = _signal(x)
    levels, hop = _frames(x, sr)
    threshold = min(10 ** (threshold_db / 20), levels.max() * .1)
    active = np.flatnonzero(levels > threshold)
    if not len(active):
        raise ValueError("Nessuna parte udibile")
    padding = round(pad * sr)
    return x[max(0, active[0] * hop - padding):(active[-1] + 1) * hop + padding]


def _fade(x: np.ndarray, sr: int, fade_in: float, fade_out: float) -> np.ndarray:
    out = x.copy()
    for data, seconds in ((out, fade_in), (out[::-1], fade_out)):
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Durata dissolvenza non valida")
        n = min(len(x), round(sr * seconds))
        if n:
            data[:n] *= np.linspace(0, 1, n, dtype=np.float32)
    return out


def join_segments(parts: Iterable[np.ndarray], sr: int, pauses: Sequence[float] | None = None) -> np.ndarray:
    """Join independently synthesized phrases, never individual streaming chunks."""
    sr = _rate(sr)
    pieces = []
    for i, raw in enumerate(parts):
        if i:
            pause = .18 if pauses is None else pauses[i-1]
            if not math.isfinite(pause) or pause < 0:
                raise ValueError("Pausa non valida")
            samples = round(sr * pause)
            _check_capacity(samples)
            pieces.append(np.zeros(samples, dtype=np.float32))
        piece = trim_silence(raw, sr, threshold_db=-55, pad=.025)
        pieces.append(_fade(piece, sr, .004, .006))
    if not pieces:
        raise ValueError("Nessun segmento audio")
    _check_capacity(sum(len(piece) for piece in pieces))
    return np.concatenate(pieces)


_DEMUXERS = "wav,mp3,flac,mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,ogg,aac,asf,avi,mpeg,mpegts,aiff"


def _ffmpeg(args: list[str], payload: bytes | None = None, log: str = "error") -> subprocess.CompletedProcess:
    proc = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-nostdin", "-loglevel", log, *args],
        input=payload, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode:
        detail = proc.stderr.decode("utf-8", "replace").strip()[-800:]
        raise ValueError(f"FFmpeg: {detail or proc.returncode}")
    return proc


def read_audio(path: str | Path, sr: int | None = None) -> tuple[np.ndarray, int]:
    """Decode the first audio stream to mono. No network protocols or playlists."""
    path = Path(path).absolute()
    if not path.is_file():
        raise FileNotFoundError(path.name)
    if sr is not None:
        sr = _rate(sr)
    # Keep an input file seekable for MP4s containing a trailing moov atom.
    # Decode common audio files directly to avoid temporary PCM files.
    if path.suffix.lower() in {".wav", ".flac", ".mp3", ".ogg"}:
        try:
            data, native = sf.read(path, dtype="float32", always_2d=True)
        except sf.LibsndfileError:
            pass
        else:
            mono = _mono(data.mean(axis=1) if data.shape[1] > 1 else data[:, 0])
            return (resample(mono, native, sr), sr) if sr else (mono, _rate(native))
    with tempfile.TemporaryDirectory(prefix="localvoice-") as tmp:
        decoded = Path(tmp) / "mono.wav"
        _ffmpeg([
            "-protocol_whitelist", "file", "-format_whitelist", _DEMUXERS,
            "-i", str(path), "-map", "0:a:0", "-vn", "-sn", "-dn", "-map_metadata", "-1",
            "-ac", "1", *(["-ar", str(sr)] if sr else []), "-c:a", "pcm_f32le",
            "-rf64", "auto", str(decoded),
        ])
        data, native = sf.read(decoded, dtype="float32")
        return _mono(data), _rate(native)


def _slice(x: np.ndarray, sr: int, start: float = 0, end: float | None = None) -> np.ndarray:
    if not math.isfinite(start) or start < 0 or (end is not None and (not math.isfinite(end) or end <= start)):
        raise ValueError("Intervallo audio non valido")
    stop = None if end is None else round(end * sr)
    return _signal(x[round(start * sr):stop])


def prepare_reference(
    paths: Sequence[str | Path], output: str | Path, start: float = 0, end: float | None = None,
    trim: bool = True, sr: int = 24000,
) -> dict:
    """Prepare a separate reference WAV. Trim times apply to the assembled take."""
    if not paths or Path(output).suffix.lower() != ".wav":
        raise ValueError("Servono almeno un campione e una destinazione WAV")
    pieces = []
    for path in paths:
        if Path(path).resolve() == Path(output).resolve():
            raise ValueError("La destinazione coincide con l'originale")
        x, _ = read_audio(path, sr)
        if pieces:
            pieces.append(np.zeros(round(.15 * sr), dtype=np.float32))
        pieces.append(_signal(x))
    selection = _slice(np.concatenate(pieces), sr, start, end)
    if trim:
        selection = trim_silence(selection, sr)
    return export_audio(_fade(selection, sr, .003, .005), sr, output)


class Effects(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    trim_start: float = Field(0, ge=0)
    trim_end: float | None = Field(None, gt=0)
    speed: float = Field(1, ge=.5, le=2)
    pitch: float = Field(0, ge=-12, le=12)
    volume: float = Field(0, ge=-60, le=24)
    denoise: float = Field(0, ge=0, le=30)
    bass: float = Field(0, ge=-15, le=15)
    treble: float = Field(0, ge=-15, le=15)
    compressor: float = Field(1, ge=1, le=12)
    deesser: float = Field(0, ge=0, le=1)
    reverb: float = Field(0, ge=0, le=1)
    normalize: bool = False
    lufs: float | None = Field(None, ge=-36, le=-8)
    limiter: float = Field(-1, ge=-18, le=0)
    fade_in: float = Field(0, ge=0)
    fade_out: float = Field(0, ge=0)


def _pipe_input(sr: int) -> list[str]:
    return ["-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0"]


def _filters(x: np.ndarray, sr: int, chain: list[str]) -> np.ndarray:
    if not chain:
        return x
    proc = _ffmpeg([
        *_pipe_input(sr), "-af", ",".join(chain), "-ar", str(sr), "-ac", "1",
        "-f", "f32le", "pipe:1",
    ], x.tobytes())
    return _signal(np.frombuffer(proc.stdout, dtype="<f4"))


def _loudnorm(x: np.ndarray, sr: int, target: float, ceiling: float) -> np.ndarray:
    if len(x) < .4 * sr:
        raise ValueError("Servono almeno 400 ms per misurare il loudness")
    # EBU R128, two passes. The second pass uses measured source parameters.
    base = f"loudnorm=I={target}:TP={max(-9, ceiling)}:LRA=11"
    proc = _ffmpeg([*_pipe_input(sr), "-af", base + ":print_format=json", "-f", "null", "-"],
                   x.tobytes(), log="info")
    log = proc.stderr.decode("utf-8", "replace")
    measured = json.loads(log[log.rfind("{"):log.rfind("}") + 1])
    fields = {"measured_I": "input_i", "measured_TP": "input_tp", "measured_LRA": "input_lra",
              "measured_thresh": "input_thresh", "offset": "target_offset"}
    for option, name in fields.items():
        value = float(measured[name])
        if not math.isfinite(value):
            raise ValueError("Livello insufficiente per misurare il loudness")
        base += f":{option}={value}"
    return _filters(x, sr, [base + ":linear=true"])


def _room(x: np.ndarray, sr: int, amount: float) -> np.ndarray:
    # Deterministic, diffuse room response. Keep clip length and timeline sync.
    from scipy.signal import oaconvolve
    t = np.arange(round(sr * .85), dtype=np.float32) / sr
    impulse = np.random.default_rng(42).standard_normal(len(t), dtype=np.float32)
    impulse *= np.exp(-8 * t)
    impulse[t < .012] = 0
    impulse /= np.linalg.norm(impulse)
    wet = oaconvolve(x, impulse)[:len(x)]
    return x + wet * amount


def _protect(x: np.ndarray, ceiling: float = -1) -> np.ndarray:
    """Attenuate peaks without boosting quiet files."""
    peak = float(np.max(np.abs(x)))
    amplitude = 10 ** (ceiling / 20)
    return x * (amplitude / peak) if peak > amplitude else x


def apply_effects(x: np.ndarray, sr: int, effects: Effects | dict | None = None) -> np.ndarray:
    sr = _rate(sr)
    e = Effects.model_validate(effects or {})
    a = _slice(_mono(x), sr, e.trim_start, e.trim_end)
    chain = []
    if e.denoise:
        chain.append(f"afftdn=nr={max(.01, e.denoise)}:tn=1")
    if e.bass:
        chain.append(f"bass=g={e.bass}:f=140")
    if e.treble:
        chain.append(f"treble=g={e.treble}:f={min(sr * .4, 4500)}")
    if e.deesser:
        chain.append(f"deesser=i={e.deesser}:m=0.5")
    if e.compressor > 1:
        chain.append(f"acompressor=threshold=0.125:ratio={e.compressor}:attack=8:release=100")
    if e.pitch:
        ratio = 2 ** (e.pitch / 12)
        chain.append(f"rubberband=tempo={e.speed}:pitch={ratio}:formant=preserved:pitchq=quality")
    elif e.speed != 1:
        chain.append(f"atempo={e.speed}")
    a = _filters(a, sr, chain)
    if e.reverb:
        a = _room(a, sr, e.reverb)
    if e.fade_in or e.fade_out:
        a = _fade(a, sr, e.fade_in, e.fade_out)
    if e.lufs is not None:
        a = _loudnorm(a, sr, e.lufs, e.limiter)
    elif e.normalize:
        a = a * (10 ** (e.limiter / 20) / float(np.max(np.abs(_signal(a)))))
    if e.volume:
        a = a * 10 ** (e.volume / 20)
    if effects and np.max(np.abs(a)) > 10 ** (e.limiter / 20):
        a = _filters(a, sr, [f"alimiter=limit={10 ** (e.limiter / 20)}:level=0:latency=1"])
    return _protect(_signal(a), e.limiter)


def export_audio(
    x: np.ndarray, sr: int, path: str | Path, sample_rate: int | None = None,
    bitrate: int | None = None, effects: Effects | dict | None = None,
) -> dict:
    """Render, validate and atomically publish a new output file. Bitrate is kb/s."""
    path = Path(path)
    fmt = path.suffix.lower().lstrip(".")
    if fmt not in {"wav", "flac", "mp3", "ogg"}:
        raise ValueError("Formato audio non supportato")
    if path.exists() and path.stat().st_size:
        raise FileExistsError("Destinazione già esistente")
    rate = _rate(sample_rate if sample_rate is not None else sr)
    config = Effects.model_validate(effects or {})
    a = apply_effects(x, sr, effects)
    if rate != sr:
        a = _protect(resample(a, sr, rate), config.limiter)
    if fmt in {"ogg", "mp3"}:
        if bitrate is None:
            if fmt == "ogg":
                bitrate = 160 if rate >= 32000 else (80 if rate >= 16000 else 32)
            else:
                bitrate = 192 if rate >= 32000 else (128 if rate >= 16000 else 64)
        if not isinstance(bitrate, int) or not 8 <= bitrate <= 320:
            raise ValueError("Bitrate non valido")
        if fmt == "mp3":
            if rate not in {8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000}:
                raise ValueError("Frequenza non supportata da MP3")
            choices = ({32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320}
                       if rate >= 32000 else {8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160})
            if bitrate not in choices or (rate < 16000 and bitrate > 64):
                raise ValueError("Bitrate MP3 incompatibile con la frequenza selezionata")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".render-", dir=path.parent) as tmp:
        dest = Path(tmp) / ("audio." + fmt)
        if fmt in {"wav", "flac"}:
            sf.write(dest, a, rate, subtype="PCM_24")
        else:
            codec = "libmp3lame" if fmt == "mp3" else "libvorbis"
            try:
                _ffmpeg([*_pipe_input(rate), "-c:a", codec, "-b:a", f"{bitrate}k", str(dest)], a.tobytes())
            except ValueError as exc:
                if fmt == "ogg" and "opening encoder" in str(exc):
                    raise ValueError(f"OGG non supporta {bitrate} kb/s a {rate} Hz") from exc
                raise
        decoded, actual_rate = read_audio(dest)
        if actual_rate != rate:
            raise ValueError("L'encoder ha modificato la frequenza richiesta")
        result = analyze(_signal(decoded), actual_rate)
        result.update(format=fmt, bytes=dest.stat().st_size)
        if fmt in {"mp3", "ogg"}:
            result["bitrate"] = bitrate
        os.replace(dest, path)
    return result


def mix_tracks(tracks: Iterable[dict], sr: int = 48000) -> np.ndarray:
    """Render trusted local clip paths with per-track volume, mute and solo.

    Track: {volume, mute, solo, clips:[{path, start, trim_start, trim_end,
    volume, fade_in, fade_out}]}. Clip start is absolute timeline time.
    """
    sr = _rate(sr)
    tracks = list(tracks)
    solo = any(t.get("solo") and not t.get("mute") for t in tracks)
    pending = []
    for track in tracks:
        if track.get("mute") or (solo and not track.get("solo")):
            continue
        volume = float(track.get("volume", 0))
        if not -96 <= volume <= 24:
            raise ValueError("Volume traccia non valido")
        for clip in track["clips"]:
            start = float(clip.get("start", 0))
            if not math.isfinite(start) or start < 0:
                raise ValueError("Posizione clip non valida")
            pending.append((round(sr * start), volume, clip))
    if not pending:
        raise ValueError("Nessuna clip attiva")
    mix = np.empty(0, dtype=np.float32)
    length = 0
    for offset, volume, clip in sorted(pending, key=lambda x: x[0]):
        data, _ = read_audio(clip["path"], sr)
        selected = _slice(data, sr, clip.get("trim_start", 0), clip.get("trim_end"))
        audio = _fade(selected, sr, clip.get("fade_in", 0), clip.get("fade_out", 0))
        gain = float(clip.get("volume", 0))
        if not -96 <= gain <= 24:
            raise ValueError("Volume clip non valido")
        stop = offset + len(audio)
        if stop > mix.size:
            # Geometric growth avoids copying the full project for every clip.
            size = max(stop, mix.size * 3 // 2)
            _check_capacity(size)
            mix.resize(size, refcheck=False)
        mix[offset:stop] += audio * 10 ** ((volume + gain) / 20)
        length = max(length, stop)
    return _protect(_signal(mix[:length]))
