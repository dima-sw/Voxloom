# Architecture

The React application and FastAPI server share one loopback origin. The Windows launcher starts the backend and opens a dedicated Edge app window. SQLite stores settings, voice records, projects and job history. Audio assets are stored separately and referenced by generated identifiers.

The single job queue coordinates model loading and cancellation. Torch and audio model inference run in separate processes. The inference workers are set to offline operation and models are opened from verified local snapshots. Kokoro uses a separate environment. Explicit download operations are the network path for models.

An engine adapter declares its capabilities and verifies an exact snapshot before inference. Add a registry entry with pinned checksums, license, expected files and storage size. Add tests for cancellation and missing snapshots before exposing the new adapter.
