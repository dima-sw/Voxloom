"""Measure waveform agreement and transcribe audit WAVs with local Whisper.

Whisper checks intelligibility. Its orthographic output cannot distinguish
a palatal nasal from a stop followed by a nasal with phonetic certainty.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.signal import correlate
import soundfile as sf

from backend import audio, language
from backend.engine import offline


def agreement(directory, first, second):
    a, _ = sf.read(directory / (first + ".wav"))
    b, _ = sf.read(directory / (second + ".wav"))
    lag = int(np.argmax(correlate(b, a, mode="full"))) - len(a) + 1
    i, j = max(0, -lag), max(0, lag)
    count = min(len(a) - i, len(b) - j)
    return dict(first=first, second=second, samples=[len(a), len(b)], lag_samples=lag,
                pearson_r=float(np.corrcoef(a[i:i + count], b[j:j + count])[0, 1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--files", nargs="*", help="Transcribe only these WAV stems")
    args = parser.parse_args()
    offline()
    import torch
    from transformers import pipeline

    torch.set_num_threads(8)
    snapshot = language._snapshots()["whisper-base"]
    folder = str(language._verified(snapshot))
    recognizer = pipeline("automatic-speech-recognition", model=folder, device="cpu",
                          model_kwargs={"local_files_only": True, "use_safetensors": True})
    names = args.files or [file.stem for file in sorted(args.directory.glob("*.wav"))]
    transcripts = {}
    for name in names:
        samples, sr = audio.read_audio(args.directory / (name + ".wav"), 16000)
        result = recognizer({"raw": samples, "sampling_rate": sr},
                            generate_kwargs={"language": "it", "task": "transcribe"})
        transcripts[name] = result["text"].strip()
        print(name, ascii(transcripts[name]), flush=True)
    pairs = [("app_plain", "official_plain"), ("app_native", "official_native"),
             ("app_style", "official_style"), ("official_normalized", "official_plain")]
    result = {"transcripts": transcripts, "waveform": [
        agreement(args.directory, a, b) for a, b in pairs
        if all((args.directory / (name + ".wav")).is_file() for name in (a, b))]}
    (args.directory / "measurements.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), "utf-8")
    print(result["waveform"])


if __name__ == "__main__":
    main()
