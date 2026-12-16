# Development guidelines

- Use the isolated Windows environments. Preserve local models, recordings, projects and preferences.
- Keep audio and text local. Obtain consent before using someone else's voice. Load only verified model snapshots.
- Keep the English and Italian interfaces functional and independent of speech language.
- Run the Python tests and frontend build before release. Validate real model inference when weights are present.
- Never commit private data, runtime files, generated audio, model weights or credentials.
