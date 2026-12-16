"""Exploratory spectral proximity probe, not a phoneme recognizer."""
import argparse
import json
from pathlib import Path

import librosa
import numpy as np

from backend import audio, language, metrics
from backend.engine import offline


def features(samples):
    samples, _ = librosa.effects.trim(samples, top_db=33)
    mfcc = librosa.feature.mfcc(y=samples, sr=16000, n_mfcc=14, n_fft=400,
                               hop_length=160, n_mels=32, fmin=75, fmax=7600)
    coeff = mfcc[1:]
    return np.concatenate([coeff, librosa.feature.delta(coeff) * .8], axis=0)


def distance(left, right):
    try:
        costs, points = librosa.sequence.dtw(X=left, Y=right, metric="euclidean",
                                             step_sizes_sigma=np.array([[1, 1], [1, 2], [2, 1]]))
    except librosa.util.exceptions.ParameterError:
        # A forced alignment that spans too much or too little speech cannot
        # be compared within the prescribed range of slopes.
        return float("inf")
    return float(costs[-1, -1] / len(points))


def classify(sample, templates):
    distances = {name: [] for name in ("palatal", "stop")}
    for label, _, ref in templates:
        value = distance(sample, ref)
        if np.isfinite(value):
            distances[label].append(value)
    if not all(distances.values()):
        return None
    return {name: float(np.mean(sorted(values)[:2])) for name, values in distances.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--saved-example", action="store_true")
    args = parser.parse_args()
    folder = args.folder
    templates = []
    for path in sorted((folder / "phone-templates").glob("*.wav")):
        name, label, control, _ = path.stem.split("-")
        if control != "0":
            continue
        samples, _ = audio.read_audio(path, 16000)
        templates.append((label, name, features(samples)))
    scale = np.concatenate([item[2] for item in templates], axis=1).std(axis=1, keepdims=True).clip(1.0)
    templates = [(label, name, ref / scale) for label, name, ref in templates]
    validation = []
    for label, voice, template in templates:
        # Keep the entire same-speaker group out of the comparison bank.
        others = [item for item in templates if item[1] != voice]
        result = classify(template, others)
        validation.append(dict(expected=label, predicted=min(result, key=result.get) if result else None, voice=voice))
    correct = sum(row["expected"] == row["predicted"] for row in validation)
    print(f"Controlli sintetici, stessa voce esclusa: {correct}/{len(validation)}", flush=True)

    offline()
    import torch
    from transformers import pipeline
    torch.set_num_threads(8)
    snapshot = language._snapshots()["whisper-base"]
    recognizer = pipeline("automatic-speech-recognition", model=str(language._verified(snapshot)), device="cpu",
                          model_kwargs={"local_files_only": True, "use_safetensors": True})
    rows = []
    pattern = "user-example/*.wav" if args.saved_example else "it_magnifico-*.wav"
    for path in sorted(folder.glob(pattern)):
        samples, rate = audio.read_audio(path, 16000)
        found = recognizer({"raw": samples, "sampling_rate": rate}, return_timestamps="word",
                           generate_kwargs={"language": "it", "task": "transcribe"})
        word = next((chunk for chunk in reversed(found["chunks"])
                     if metrics.tokens(chunk["text"]) == ["magnifico"]), None)
        bounds = word["timestamp"] if word else (None, None)
        result = None
        if bounds[0] is not None and bounds[1] is not None and bounds[1] - bounds[0] > .2:
            clip = samples[max(0, round((bounds[0] - .015) * rate)):round((bounds[1] + .02) * rate)]
            result = classify(features(clip) / scale, templates)
        rows.append(dict(file=path.name, bounds=bounds, distance=result))
        print(path.stem, result, flush=True)
    filename = "phone-probe-example.json" if args.saved_example else "phone-probe.json"
    (folder / filename).write_text(json.dumps({"validation": validation, "rows": rows}, indent=2), "utf-8")


if __name__ == "__main__":
    main()
