# Security

Course Splat includes a local Studio and CLI for trusted models and camera paths. Memory mapping, file-length validation, hash binding and no-clobber output do not sandbox a malicious file. Large models and NPZ inputs can exhaust memory, GPU resources or disk. Use isolated environments with resource limits before reviewing unfamiliar inputs.

The optional CUDA extension runs native code. Only configure a locally trusted build. Verify its SHA-256 against a previously trusted reference. Leave both extension environment variables unset for the normal gsplat loader.

## Reporting

If the repository shows **Security → Report a vulnerability**, use the private form. If the form is unavailable, request a private contact from the maintainer without publishing sensitive details. Do not attach private data or credentials to an issue. Provide the affected version, platform and a minimal synthetic reproducer privately.
