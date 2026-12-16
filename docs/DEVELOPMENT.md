# Development

Use Windows x64, the runtimes created by Install.cmd and the lockfiles in this repository. Do not copy installed runtimes between different checkout paths.

- Run `.venv\Scripts\python.exe -m pytest` for backend tests.
- Run `npm ci` and `npm run build` inside frontend using the local Node runtime.
- The browser smoke script needs Windows Edge, a built frontend, and a verified local Kokoro snapshot. Use `scripts/browser_smoke.mjs` via the local Node runtime. Use its advanced switches only when the corresponding models are installed. Run it with the normal service stopped.
- Benchmarks must identify hardware, model revision, parameters and warmup conditions. Save data and generated audio outside Git.

For new models, use a test data directory and import an existing snapshot explicitly rather than downloading a second copy.

## Release verification

The Windows 11 release checkout used a space and a non-ASCII character in its path. Setup created its own runtime, Python environment, frontend build and database. The NSIS installer compiled and extracted to a second Unicode path in portable mode. Existing model weights were made available through the configured model directory and verified against the pinned manifests. All 43 model artifact URLs returned a successful response to a HEAD request. The test did not redownload those artifacts.

The Python suite passed 61 tests. The browser smoke covered English and Italian preferences, speech-language independence, managed audio export, the project timeline, Kokoro, GPU voice conversion and three-stem separation, CPU diarization and the VoxCPM2 pronunciation comparison. Separate offline runs exercised VoxCPM2 voice design and cloning with a synthetic reference, and Whisper, OPUS-MT and video dubbing.
