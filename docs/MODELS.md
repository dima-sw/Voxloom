# Model setup and registry

No weights are installed by default. AI Models supports download, progress, SHA-256 verification, import, changing the model directory and deleting a verified snapshot. VoxCPM2 and Kokoro can be loaded and unloaded explicitly. Production engines load on demand. Turn off offline mode only for requested downloads, then turn it back on for offline use. Move or import weights separately when migrating a project.

The model metadata and expected revision are recorded in `backend/models.py` and `backend/language_assets.json`. These manifests are the source of truth for exact file lists, sizes and hashes. Pinned upstream addresses for release assets are part of the same registry.

## VoxCPM2

- Source [voxcpm2](https://huggingface.co/openbmb/VoxCPM2)
- Snapshot `7936080b41163874f38610f46f438e2c0757f9fd`
- Download 4,961 MB
- Terms Apache-2.0
- Target Windows x64, NVIDIA RTX 5070 Ti, SM120, BF16, ~8 GB VRAM
- Files `README.md`, `config.json`, `special_tokens_map.json`, `tokenization_voxcpm2.py`, `tokenizer.json`, `tokenizer_config.json`, `audiovae.pth`, `model.safetensors`

## Kokoro 82M

- Source [kokoro](https://github.com/thewh1teagle/kokoro-onnx)
- Snapshot `model-files-v1.1`
- Download 354 MB
- Terms Apache-2.0
- Target Windows x64 CPU, ONNX Runtime
- Files `kokoro-v1.0.onnx`, `voices-v1.0.bin`

## OpenVoice V2

- Source [openvoice](https://huggingface.co/myshell-ai/OpenVoiceV2)
- Snapshot `fd981100305a0e4291f93a9ad169c6d9f7bed54a`
- Download 131 MB
- Terms MIT
- Target Windows x64, CUDA or CPU
- Files `config.json`, `checkpoint.pth`

## pyannote · ERes2Net

- Source [diarization](https://github.com/k2-fsa/sherpa-onnx)
- Snapshot `segmentation-3.0-eres2net-base`
- Download 47 MB
- Terms MIT / Apache-2.0
- Target Windows x64 CPU, sherpa-onnx
- Files `segmentation.tar.bz2`, `embedding.onnx`

## BandIt v2 Multilingual

- Source [bandit](https://zenodo.org/records/12701995)
- Snapshot `12701995`
- Download 447 MB
- Terms CC BY-SA 4.0
- Target Windows x64, CUDA or CPU
- Files `checkpoint-multi.ckpt`

## whisper-base

- Source [whisper-base](https://huggingface.co/openai/whisper-base)
- Snapshot `e37978b90ca9030d5170a5c07aadb050351a65bb`
- Download 295 MB
- Terms Apache-2.0 weights per model card
- Target Windows x64 CPU
- Files `added_tokens.json`, `config.json`, `generation_config.json`, `merges.txt`, `model.safetensors`, `normalizer.json`, `preprocessor_config.json`, `README.md`, `special_tokens_map.json`, `tokenizer.json`, `tokenizer_config.json`, `vocab.json`

## opus-mt-it-en

- Source [opus-mt-it-en](https://huggingface.co/Helsinki-NLP/opus-mt-it-en)
- Snapshot `42556a0848fc726f4d27399f20b19ff6f01afe11`
- Download 348 MB
- Terms Apache-2.0 per model card
- Target Windows x64 CPU
- Files `config.json`, `generation_config.json`, `pytorch_model.bin`, `README.md`, `source.spm`, `target.spm`, `tokenizer_config.json`, `vocab.json`

## opus-mt-en-it

- Source [opus-mt-en-it](https://huggingface.co/Helsinki-NLP/opus-mt-en-it)
- Snapshot `be5a254d936f1a8c8da080406ca582a6615e6658`
- Download 347 MB
- Terms Apache-2.0 per model card
- Target Windows x64 CPU
- Files `config.json`, `generation_config.json`, `pytorch_model.bin`, `README.md`, `source.spm`, `target.spm`, `tokenizer_config.json`, `vocab.json`

Download terms do not grant rights to the training datasets. See the [third-party notices](../THIRD_PARTY_NOTICES.md) before redistribution.
