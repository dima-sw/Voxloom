# Security

Run the service on its default loopback address. It has no account authentication for use as a shared network service. Keep it away from untrusted local users and software. Use the official model entries in the Model Manager and keep the runtime and operating system updated.

For a suspected vulnerability, use GitHub's private vulnerability reporting form if available. Include the affected version, impact and steps to identify the issue. Keep recordings, tokens and personal files out of reports.

The December 2026 lockfile audit found no advisories for the Python distributions indexed by PyPI or for npm packages. The CUDA builds of PyTorch and torchaudio are distributed separately and were outside the PyPI audit. PyTorch 2.8 is affected by an [upstream checkpoint-loading advisory](https://github.com/pytorch/pytorch/security/advisories/GHSA-63cw-57p8-fm3p). The application restricts supported model entries to known files and validates pinned digests on installation and import. Keep checkpoint folders under your control and do not load untrusted checkpoint files with the application runtime.
