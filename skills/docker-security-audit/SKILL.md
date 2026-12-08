---
name: docker-security-audit
description: Audit Dockerfiles and compose manifests for root execution, unpinned base images, secret leaks, and curl-pipe-shell supply-chain risks.
preserve_full: true
metadata:
  pathPatterns:
    - 'Dockerfile'
    - '*.dockerfile'
    - 'docker-compose.yml'
    - 'docker-compose.yaml'
  promptSignals:
    allOf:
      - [dockerfile, security]
      - [docker, audit]
      - [container, hardening]
    anyOf:
      - root
      - cwe
      - secrets
      - unpinned
---
# Dockerfile Security & Hardening Audit

Follow every step below when auditing or repairing container build files. Do not guess findings — inspect the target `Dockerfile` directly or run the bundled `scripts/check_dockerfile.py` analyzer.

## Audit Workflow
1. Run deterministic static checks (or run `python scripts/check_dockerfile.py <path/to/Dockerfile>`): inspect `FROM`, `USER`, `ARG`, `ENV`, `RUN`, `COPY`, and `HEALTHCHECK`.
2. Flag unpinned `:latest` or floating major base image tags (`DF002` / CWE-1395) and recommend an explicit minor version + digest pin or slim/distroless base.
3. Verify non-root execution (`USER` directive with numeric UID or non-root user before `CMD`/`ENTRYPOINT`) to avoid container root escalation (`DF001` / CWE-250).
4. Detect hardcoded secrets or tokens in `ARG`/`ENV` (`DF003` / CWE-312, CWE-798) and move runtime credentials to build secrets (`--mount=type=secret`) or runtime environment injection.
5. Check `RUN` commands for piped remote shell downloads (`curl` or `wget` piped into a shell) or unsigned installers (`DF004` / CWE-829) and verify multi-stage builds strip build tools, SSH keys, and `.git` directories (`DF005`).

## Key References
- Detailed CWE remediations live in `references/cwe-checklist.md`.
- Deterministic JSON checker script lives at `scripts/check_dockerfile.py`.
