# Dockerfile Security CWE Checklist

| Rule | Severity | CWE | Safe Pattern |
|---|---|---|---|
| `DF001` | CRITICAL | CWE-250 | Create dedicated user (`addgroup`/`adduser` or `USER 10001:10001`) before `CMD`/`ENTRYPOINT`. |
| `DF002` | HIGH | CWE-1395 | Pin explicit version & SHA256 digest (e.g. `FROM node:22.11-bookworm-slim@sha256:...`). |
| `DF003` | CRITICAL | CWE-312 | Never bake secrets into `ARG`/`ENV`; use `--mount=type=secret` during build or runtime secrets. |
| `DF004` | HIGH | CWE-829 | Avoid `curl ... | bash`; download versioned packages via OS package manager or verify SHA256 before execution. |
