<p align="center">
  <img src="./logo.png" width="220" alt="Voxloom mascot">
</p>

<h1 align="center">Voxloom</h1>

<p align="center">
  <strong>Give your imagination a voice.</strong>
</p>

<p align="center">
  Create. Clone. Express. Imagine.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/License-MIT-brightgreen" alt="MIT License">
  <img src="https://img.shields.io/badge/Platform-Windows-blue" alt="Windows">
  <img src="https://img.shields.io/badge/AI-Local_Inference-blueviolet" alt="Local AI">
  <img src="https://img.shields.io/badge/Acceleration-NVIDIA_CUDA-76B900" alt="CUDA">
  <img src="https://img.shields.io/badge/Languages-EN_%7C_IT-orange" alt="Languages">
  <img src="https://img.shields.io/badge/Subscriptions-None-success" alt="No subscriptions">
</p>

---

## What is Voxloom?

Voxloom is a free, open-source AI voice creation and audio production studio that runs directly on your computer.

Design entirely new voices from natural language descriptions, clone your own voice, bring characters to life, generate expressive narration, create dialogues, and dub videos into another language.

Unlike cloud-based voice generation platforms, Voxloom puts you in control of your models, recordings, projects and creative workflow.

**No subscriptions. No generation credits. No mandatory accounts. No cloud inference.**

Download the AI models you need and start creating locally, with no artificial generation quotas.

Whether you are a content creator, game developer, filmmaker, storyteller, programmer or simply curious about artificial intelligence, Voxloom gives you a workspace for experimenting with the possibilities of AI-generated audio.

Your imagination is the starting point. Your computer does the rest.

## Why Voxloom?

| | Voxloom | Typical cloud-based voice platforms |
|---|---|---|
| Local AI inference | Yes | Usually no |
| Monthly subscription | None | Often required |
| Generation credits | None | Often limited |
| Personal voice recordings | Stored locally | May require uploads |
| Offline generation | After setup | Usually unavailable |
| Multiple AI engines | Yes | Provider-dependent |
| Customizable source code | Yes | Usually unavailable |
| English and Italian | Yes | Provider-dependent |

Voxloom is designed to give creators more freedom, privacy and control without depending on a single AI provider.

## Features

### Text-to-Speech

Turn written text into expressive, natural-sounding speech.

- Generate speech in English and Italian.
- Select different AI engines and voice profiles.
- Customize style, emotion and delivery.
- Listen to generated audio and regenerate individual passages.
- Export audio for videos, podcasts, games and other projects.

### Voice Design

Create entirely new voices using text descriptions.

Describe the voice you imagine:

- A mysterious fantasy narrator.
- A charismatic content creator.
- An energetic anime protagonist.
- A calm documentary presenter.
- A friendly virtual assistant.
- A dramatic video game villain.

Generate multiple variations, compare the results and save your favorite voice to your personal library.

### Voice Cloning

Create a reusable digital version of your own voice or another authorized voice.

- Record directly from your microphone.
- Import existing audio samples.
- Create persistent voice profiles.
- Generate new speech with a reference voice.
- Experiment with different emotional styles and speaking rhythms.
- Use supported cross-language voice generation workflows.

Keep your identity while exploring new ways of expressing yourself.

### Emotion and Style Control

Make voices more expressive using natural language instructions.

Experiment with:

- Happiness and excitement.
- Sadness and disappointment.
- Confidence and charisma.
- Mystery and suspense.
- Calm and reassuring delivery.
- Conversational storytelling.
- Cinematic narration.
- Whispering and dramatic performances.

Available controls and results depend on the selected AI engine.

### Voice Library

Build your own collection of reusable voices.

Save, organize, preview, edit, duplicate, import and export voice profiles.

Your original recordings and voice profiles remain on your computer.

### Voice Conversion

Transform an existing audio recording using a different vocal identity.

OpenVoice V2 transfers vocal characteristics from a reference voice while using the original speech recording as the source.

### Audio Studio

Create complete audio productions in a single workspace.

- Multitrack timeline.
- Dialogue creation.
- Audiobook projects.
- Audio mixing.
- Track volume control.
- Audio effects.
- Equalization.
- Compression.
- Pitch adjustment.
- Speed adjustment.
- Normalization.
- Audio export.

### AI Dubbing

Translate and recreate spoken content in another language.

Voxloom combines local transcription, translation, speaker identification and speech generation.

The dubbing workflow supports English and Italian, with optional separation of dialogue, music and sound effects.

Review the translated script, assign voices to speakers and export the resulting production.

### Pronunciation Tools

Fine-tune speech generation when AI models mispronounce specific words.

Voxloom includes pronunciation dictionary tools and A/B comparisons for supported workflows, allowing you to experiment without permanently modifying your original script.

### AI Model Manager

Install only the models you need.

- Download models from their configured sources.
- Monitor download progress.
- Verify model integrity.
- Import existing local model snapshots.
- Change model storage locations.
- Load and unload supported models.
- Archive installed models for future use.

### Benchmark Lab

Compare models and generation settings using measurable performance data and subjective listening tests.

Evaluate generation speed, audio duration, pronunciation, similarity and naturalness.

### Local API

Integrate Voxloom into your own applications.

Potential use cases include game development, virtual assistants, automated video production, interactive characters and custom audio workflows.

See the [API documentation](docs/API.md) for available endpoints.

---

## Supported AI Models

Voxloom brings multiple specialized AI engines together.

| Model | Primary purpose | Execution |
|---|---|---|
| VoxCPM2 | Voice design, cloning, expressive TTS | NVIDIA GPU |
| Kokoro 82M | Lightweight preset text-to-speech | CPU |
| OpenVoice V2 | Voice conversion | GPU / CPU |
| pyannote + ERes2Net | Speaker identification and diarization | CPU |
| BandIt v2 | Dialogue, music and effects separation | GPU / CPU |
| Whisper Base | Speech transcription | CPU |
| OPUS-MT | English and Italian translation | CPU |

Models are downloaded separately and are not included in the source repository.

Each model has its own license, capabilities and hardware requirements.

See [Models and storage](docs/MODELS.md) for additional information.

---

## Getting Started

### Step 1 — Download Voxloom

Install Git for Windows if it is not already available.

Open Command Prompt and run:

```cmd
git clone https://github.com/dima-sw/Voxloom.git
cd Voxloom
```

Alternatively, download the source archive using GitHub's **Code → Download ZIP** option and extract it to a folder on your computer.

### Step 2 — Install dependencies

Open the Voxloom folder and double-click:

```cmd
Install.cmd
```

The installer prepares the required local environment, including Python, application dependencies and frontend components.

To include the optional Kokoro CPU speech engine runtime, use:

```cmd
Install.cmd -Kokoro
```

An internet connection is required during the initial installation.

### Step 3 — Launch Voxloom

Double-click:

```cmd
Start.cmd
```

Voxloom opens in a dedicated Microsoft Edge application window.

No AI model weights are required to launch the interface.

### Step 4 — Install your first AI model

1. Open **Settings**.
2. Temporarily disable **Offline mode**.
3. Navigate to **AI Models**.
4. Select **VoxCPM2** for voice design and cloning, or **Kokoro** for lightweight preset speech.
5. Download and install your selected model.
6. Re-enable offline mode after downloading the required models.

You can now generate speech locally.

---

## Quick Tutorial

### Create your first audio in three steps

**1. Open Text to Speech**

Choose an installed speech engine and select an available voice.

**2. Enter your text**

For example:

> Every great invention begins with a simple question: what if?

Optionally, customize the delivery:

> Confident, charismatic and energetic. Natural conversational pace, expressive intonation and short pauses.

**3. Generate and listen**

Click **Generate speech**, listen to the result and export your audio.

That's it. Your first AI-generated voice recording is ready.

### Design your own voice

1. Open **Voice Design**.
2. Describe the voice you want to create.

   Example:

   > A charismatic young adult male with a warm, expressive voice, playful confidence and an engaging storytelling style.

3. Enter a sample script.
4. Select the number of variants.
5. Click **Generate variants**.
6. Listen to the generated voices.
7. Save your favorite result as a reusable synthetic voice.

Your new voice is now available for future generations.

### Clone your own voice

1. Open **Voice Cloning**.
2. Record yourself using your microphone or import a clean audio recording.
3. Confirm that you have the necessary rights or consent.
4. Create and save your voice profile.
5. Open **Text to Speech**.
6. Select your cloned voice.
7. Enter a new script and generate speech.

You can also experiment with style instructions to make your own voice more confident, expressive or engaging.

For example:

> Preserve the original speaker's identity and timbre. Add natural charisma, confidence, playful curiosity and an energetic conversational delivery.

### Create a video dub

1. Open the dubbing workspace.
2. Import an audio or video file.
3. Select the source and target languages.
4. Analyze the source recording.
5. Review the transcription and translation.
6. Assign a voice to each speaker.
7. Generate and preview the dubbed audio.
8. Export the resulting production.

Dubbing uses local models and may require additional model downloads.

---

## Hardware Requirements

Voxloom is designed to run on consumer hardware without requiring enterprise-grade GPUs or dedicated AI servers.

Different AI engines have different computational requirements. Some use GPU acceleration, while others run entirely on the CPU.

### Recommended starting configurations

| Use case | Suggested hardware |
|---|---|
| Lightweight text-to-speech | Modern desktop or laptop CPU |
| Kokoro speech generation | CPU with approximately 8–16 GB of system RAM |
| Voice design and cloning | Compatible NVIDIA GPU with sufficient VRAM |
| VoxCPM2 inference | Approximately 8 GB of available VRAM as an initial target |
| Advanced audio production | 16–32 GB of system RAM |
| Multiple AI workflows | 32 GB RAM and a GPU with 12–16 GB VRAM |

These are preliminary recommendations, not officially validated minimum requirements.

Actual requirements depend on the selected model, precision, audio length, workload, runtime compatibility and available system resources.

### Can I use Voxloom without a powerful GPU?

Yes, for supported CPU-based features.

Kokoro provides a lightweight speech generation option, while several transcription, translation and audio processing workflows also support CPU execution.

You do not need a high-end graphics card to use every part of Voxloom.

GPU-based voice design and cloning require compatible hardware and sufficient available VRAM.

### Tested configuration

Voxloom has been validated on:

- Windows 11.
- NVIDIA GeForce RTX 5070 Ti with 16 GB VRAM.
- AMD Ryzen 7 9800X3D.
- 32 GB system RAM.
- CUDA acceleration with BF16 inference.

In observed workloads, VoxCPM2 has generated audio without continuously saturating the GPU, with utilization around 40% in some cases.

This suggests potential headroom on the tested system, but does not establish compatibility or performance on lower-end GPUs.

Additional hardware configurations are welcome for community testing.

If you successfully run Voxloom on a different GPU or CPU, consider sharing your hardware specifications and performance results.

See [Measured benchmarks](docs/BENCHMARKS.md) for documented performance measurements.

---

## Storage Requirements

The source repository does not contain AI model weights or installed dependencies.

Approximate individual model download sizes:

| Model | Download size |
|---|---:|
| VoxCPM2 | 4.96 GB |
| Kokoro | 354 MB |
| OpenVoice V2 | 131 MB |
| Speaker diarization | 47 MB |
| BandIt v2 | 447 MB |
| Whisper Base | 295 MB |
| English-to-Italian translation | 347 MB |
| Italian-to-English translation | 348 MB |

Additional storage is required for application dependencies, installed runtimes, caches and generated audio.

You can choose where models are stored and install only the ones required for your workflow.

---

## Privacy by Design

Your voice belongs to you.

Voxloom performs AI inference using locally installed models.

Your recordings, voice profiles, generated speech and projects are stored locally and are excluded from the public source repository.

- No mandatory cloud inference.
- No mandatory user account.
- No subscription-based generation limits.
- No requirement to upload personal voice recordings to an external AI service.
- Local project and voice storage.
- Offline generation after installation and model setup.

Internet access is required for initial dependency installation, updates and explicitly requested model downloads.

The local application server binds to loopback by default.

See the [security documentation](SECURITY.md) for additional details.

## Responsible Use

Voice generation and cloning are powerful creative technologies.

Only clone voices for which you have the necessary rights or explicit consent.

Do not use generated voices for fraud, deceptive impersonation, harassment or unauthorized reproduction of another person's identity.

Respect the applicable licenses and usage conditions of the underlying AI models.

---

## Updating Voxloom

Stop the running application:

```cmd
Stop.cmd
```

Download the latest source changes:

```cmd
git pull
```

Update the application environment:

```cmd
Update.cmd
```

Launch Voxloom again:

```cmd
Start.cmd
```

Back up your personal projects and voice library before major updates.

## Troubleshooting

If you encounter installation problems or GPU compatibility issues, run:

```cmd
Diagnostics.cmd
```

For additional help, see:

- [Installation guide](docs/INSTALLER.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Known limitations](docs/KNOWN_ISSUES.md)
- [Model configuration](docs/MODELS.md)

## Documentation

| Document | Description |
|---|---|
| [Installation](docs/INSTALLER.md) | Setup and deployment |
| [Architecture](docs/ARCHITECTURE.md) | Application architecture |
| [AI Models](docs/MODELS.md) | Supported engines and model management |
| [Local API](docs/API.md) | Developer integration |
| [Audio Processing](docs/AUDIO.md) | Audio tools and processing |
| [Production Tools](docs/PRODUCTION.md) | Dubbing and production workflows |
| [Benchmarks](docs/BENCHMARKS.md) | Performance measurements |
| [Development](docs/DEVELOPMENT.md) | Development and testing |
| [Security](SECURITY.md) | Security information |
| [Changelog](CHANGELOG.md) | Project changes |

---

## Project Status

Voxloom is under active development.

AI-generated speech quality depends on the selected model, language, reference recording and generation settings.

Some outputs may require manual review, particularly for pronunciation, emotional consistency, audio separation and dubbing synchronization.

Bug reports, hardware compatibility reports and feature suggestions are welcome through GitHub Issues.

## License

Voxloom's original application code is released under the MIT License.

Integrated AI models, dependencies and third-party components retain their respective licenses.

See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for details.

## Support the Project

If you find Voxloom useful, consider giving the repository a star.

It helps the project reach more creators and developers interested in local AI technologies.

---

<p align="center">
  <strong>Built for creators. Powered by local AI.</strong>
</p>

<p align="center">
  Your voices. Your ideas. Your machine.
</p>

<p align="center">
  <strong>Voxloom — Give your imagination a voice.</strong>
</p>