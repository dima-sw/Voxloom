"""Convert two authorized files offline, and report actual output and timing."""
import argparse
import json
from pathlib import Path
from threading import Event

import numpy as np

from backend import audio, conversion


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    args = parser.parse_args()
    stats = conversion.convert(args.source.resolve(), args.reference.resolve(),
                               args.output.resolve(), args.device, lambda _: None, Event())
    original, rate = audio.read_audio(args.source, 22050)
    result, output_rate = audio.read_audio(args.output)
    assert rate == output_rate and len(original) == len(result)
    assert np.isfinite(result).all() and np.ptp(result) > .005
    assert np.sqrt(np.mean((original - result) ** 2)) > .005
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
