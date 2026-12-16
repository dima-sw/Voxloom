<p align="center">
  <img src="./logo.png" width="220" height="220" alt="Voxloom logo">
</p>

<h1 align="center">Voxloom</h1>
<p align="center"><strong>Give your imagination a voice.</strong></p>

Voxloom Studio is a Windows application for AI voice generation and audio production. It combines local speech models with a voice library, audio editor and dubbing tools. The interface and supported speech workflows cover English and Italian.

## Features

- Text-to-speech, voice design, voice cloning and style instructions with VoxCPM2.
- Faster preset speech on CPU with Kokoro and file-based voice conversion with OpenVoice.
- Voice and project libraries, timeline editing, mixing and audio export.
- Transcription, translation, speaker diarization and dialogue, music and effects separation.
- Model downloads and integrity checks, benchmark tools, and a loopback API.

## Windows quick start

1. Install Git for Windows and clone this repository. An up-to-date NVIDIA driver is recommended for CUDA inference.
2. Run `Install.cmd` from the checkout. Use `Install.cmd -Kokoro` to install the optional CPU speech runtime too. Setup fetches Python, dependencies and the frontend toolchain into the project directory.
3. Run `Start.cmd`. The app opens in a dedicated Microsoft Edge window. Headless startup uses `Start.cmd -NoWindow`.
4. In Settings, turn off the offline switch to download a model in AI Models. Enable offline mode again when downloads have finished. You can also import a pinned local snapshot.
5. Run `Stop.cmd` before updating. Pull the source update and run `Update.cmd`.

The application starts without model weights. Choose VoxCPM2 for design and cloning, Kokoro for CPU preset speech, or the optional models for production features. [Installation and setup build](docs/INSTALLER.md) · [Models and storage](docs/MODELS.md)

## Hardware and limitations

The validated configuration was Windows 11, an RTX 5070 Ti with 16 GB VRAM, a Ryzen 7 9800X3D and 32 GB RAM. The Ryzen 7 9700X is also a target configuration and still needs independent validation. Memory estimates depend on model, workload and other applications. An NVIDIA GPU is required for the tested CUDA path. Only features with a CPU option can fall back to CPU, and performance varies.

Pronunciation, expressiveness and language coverage depend on the engine. Some dubbing and separation outputs need review. The project includes file-based voice conversion. [Known limitations](docs/KNOWN_ISSUES.md) · [Measured benchmarks](docs/BENCHMARKS.md)

## Privacy and consent

Inference uses installed local models. The launcher binds to loopback. Installers and explicitly requested model downloads use the network. The data directory contains your own projects, voice profiles and recordings and is excluded from Git. Back it up while the server is stopped. Use only voices for which you have the necessary rights or consent. [Security](SECURITY.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

[Architecture](docs/ARCHITECTURE.md) · [Local API](docs/API.md) · [Tests and development](docs/DEVELOPMENT.md) · [Changelog](CHANGELOG.md)
