"""Check genuine three-stem separation on an original stereo fixture."""
import argparse
import json
from pathlib import Path
from threading import Event

import numpy as np
from scipy.signal import butter, sosfilt

from backend import separation


def mix(speech_path, output):
    sr = separation.RATE
    source = separation.read_stereo(speech_path)
    speech = source.mean(axis=1)
    speech = np.pad(speech, (sr // 2, sr))
    phase = np.arange(len(speech), dtype=np.float64) / sr
    music = .025 * sum(np.sin(2 * np.pi * freq * phase) for freq in (130.81, 196, 261.63, 329.63))
    music *= .55 + .45 * np.sin(2 * np.pi * 1.6 * phase) ** 2
    prng = np.random.default_rng(42)
    noise = sosfilt(butter(3, [150, 4400], fs=sr, btype="bandpass", output="sos"), prng.normal(size=len(phase)))
    effects = np.zeros_like(phase)
    for position in (.25, 1.75, 4.5):
        distance = phase - position
        effects += np.where(distance >= 0, np.exp(-13 * np.maximum(distance, 0)), 0) * noise * .11
    stems = dict(speech=np.column_stack((speech,speech)), music=np.column_stack((music,.7*music)),
                 sfx=np.column_stack((.6*effects,effects)))
    mixture = sum(stems.values())
    separation.write_track(output, mixture)
    return stems, mixture


def sdr(reference, estimate):
    alpha = np.sum(reference * estimate) / np.sum(reference * reference)
    signal = reference * alpha
    return float(10 * np.log10((np.sum(signal ** 2) + 1e-10) / (np.sum((signal - estimate) ** 2) + 1e-10)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("speech", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    mixture_path = args.output / "mixture.wav"
    stems, mixture = mix(args.speech, mixture_path)
    report = separation.separate(mixture_path, args.output, args.device, lambda _: None, Event())
    for name in stems:
        stem = separation.read_stereo(args.output / (name + ".wav"))
        assert stem.shape == mixture.shape and np.ptp(stem) > .0005
        report["stems"][name]["si_sdr_improvement"] = sdr(stems[name], stem) - sdr(stems[name], mixture)
    (args.output / "report.json").write_text(json.dumps(report, indent=2), "utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
