# Benchmarks

The measured VoxCPM2 long-form Italian case synthesized 36 seconds of audio in approximately 36 seconds with the model warm. The tested machine used Windows 11, an RTX 5070 Ti, a Ryzen 7 9800X3D and 32 GB RAM. This measurement is specific to the recorded BF16 experiment and does not guarantee performance on future versions or different hardware.

Useful comparisons include cold load time, warm inference time, generated duration, sample rate, model revision and peak process memory. Measure speech recognition separately from subjective pronunciation. `scripts/benchmark.py`, `scripts/benchmark_kokoro.py` and the audit scripts generate local reports. No audio or diagnostic data ships in the repository.
