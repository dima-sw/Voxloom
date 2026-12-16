"""Make local acoustic controls with explicit Kokoro phonemes for the audit."""
import argparse
from pathlib import Path
import wave

import numpy as np
from kokoro_onnx import Kokoro


LABELS = {"palatal": "maɲˈɲifiko", "stop": "maɡnˈifiko"}
VOICES = ("if_sara", "im_nicola", "af_heart", "am_michael")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    kokoro = Kokoro("models/kokoro/kokoro-v1.0.onnx", "models/kokoro/voices-v1.0.bin")
    for voice in VOICES:
        for label, ipa in LABELS.items():
            for speed in (.9, 1.1):
                values, sr = kokoro.create(ipa, voice, speed=speed, lang="it", is_phonemes=True)
                with wave.open(str(args.folder / f"{voice}-{label}-0-{speed}.wav"), "wb") as file:
                    file.setparams((1, 2, sr, 0, "NONE", "not compressed"))
                    file.writeframes(np.rint(values.clip(-1, 1) * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    main()
