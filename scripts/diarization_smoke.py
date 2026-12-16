"""Check diarization on alternating statements from two known synthetic speakers."""
import argparse
import json
from pathlib import Path
from threading import Event

import numpy as np
import soundfile as sf

from backend import audio, diarization


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("mixed", type=Path)
    args = parser.parse_args()
    rate = 16000
    first = audio.read_audio(args.first, rate)[0]
    second = audio.read_audio(args.second, rate)[0]
    gap = np.zeros(rate)
    material = [first, second, first, second]
    samples = np.concatenate([part for utterance in material for part in (utterance, gap)])
    sf.write(args.mixed, samples, rate)
    result = diarization.analyze(args.mixed, None, lambda _: None, Event())
    print(json.dumps(result, indent=2))
    predictions = []
    offset = 0
    for utterance in material:
        middle = (offset + len(utterance) / 2) / rate
        predictions.append(next((span["speaker"] for span in result["segments"]
                                 if span["start"] <= middle <= span["end"]), None))
        offset += len(utterance) + len(gap)
    assert result["speaker_count"] == 2, result
    assert predictions[0] == predictions[2] and predictions[1] == predictions[3], predictions
    assert None not in predictions and predictions[0] != predictions[1], predictions


if __name__ == "__main__":
    main()
