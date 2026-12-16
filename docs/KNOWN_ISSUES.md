# Known limitations

- Windows is the tested system. The desktop launcher uses Microsoft Edge and the backend is intended for a single local user.
- Italian pronunciation and voice expressiveness vary by model, sample, seed and text. VoxCPM2 does not expose a documented Italian IPA input mode.
- Voice conversion is file-based. Overlapping speakers and music may reduce diarization or separation accuracy. Dubbing aligns to timing estimates and does not synthesize lip movement.
- Large projects and models need free RAM, VRAM and disk space. CPU support is feature-specific.
- Initial installation and model downloads require internet access. Offline inference is available when the required snapshots are installed.
