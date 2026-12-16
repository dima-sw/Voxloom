# Windows installation

Run `Install.cmd` from the source checkout. It downloads the pinned uv, Python and Node runtimes, installs locked dependencies, builds the frontend and runs diagnostics. It does not update GPU drivers or modify global Python. The FFmpeg dependency is supplied by the Python wheel. Enable the separate Kokoro runtime with `Install.cmd -Kokoro`.

Start using `Start.cmd` or `Start.cmd -NoWindow`. An unused port 8765 is required. Startup initializes the local data directory and database. Select the downloads you want in AI Models. `Diagnostics.cmd` displays CUDA and device status. A compatible runtime and NVIDIA driver are required for CUDA work. CPU-capable engines have separate controls.

For a new setup program, install and build the source first, then run `powershell -NoProfile -File scripts/Build-Installer.ps1`. The user-scoped x64 NSIS setup packages the frontend and application sources. It fetches dependencies on first installation and models remain separate. The locally built installer is unsigned.

`Install.cmd -Offline` is for a machine with the toolchains and cached package artifacts already available. It does not prepare a network-free install on a fresh machine. Stop the instance before using `Update.cmd`. Uninstall scripts preserve user projects and models.
