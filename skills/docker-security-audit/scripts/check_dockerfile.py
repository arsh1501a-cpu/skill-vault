"""Pure-stdlib static Dockerfile security checker bundled with docker-security-audit."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_SECRET_VAR_RE = re.compile(r"^\s*(?:ENV|ARG)\s+([A-Z0-9_]*(?:SECRET|TOKEN|PASSWORD|PASS|KEY|AUTH)[A-Z0-9_]*)\s*=\s*(\S+)", re.IGNORECASE)
_CURL_PIPE_RE = re.compile(r"\b(?:curl|wget)\b[^\n|]*\|\s*(?:sh|bash|zsh)\b", re.IGNORECASE)


def inspect_dockerfile(path: Path) -> dict[str, object]:
    """Return structured Dockerfile hardening findings."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    findings: list[dict[str, str]] = []
    has_non_root_user = False

    for idx, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        upper = stripped.upper()

        if upper.startswith("FROM "):
            image = stripped[5:].strip().split()[0]
            if ":latest" in image.lower() or (":" not in image and "@" not in image and image.lower() != "scratch"):
                findings.append({"id": "DF002", "severity": "HIGH", "cwe": "CWE-1395", "line": str(idx), "detail": f"Unpinned base image: {image}"})

        if upper.startswith("USER "):
            user_val = stripped[5:].strip().split(":")[0].lower()
            if user_val not in {"root", "0"}:
                has_non_root_user = True

        sec_m = _SECRET_VAR_RE.match(stripped)
        if sec_m and sec_m.group(2) not in {'""', "''"}:
            findings.append({"id": "DF003", "severity": "CRITICAL", "cwe": "CWE-312", "line": str(idx), "detail": f"Hardcoded default for {sec_m.group(1)}"})

        if _CURL_PIPE_RE.search(stripped):
            findings.append({"id": "DF004", "severity": "HIGH", "cwe": "CWE-829", "line": str(idx), "detail": "Remote script piped directly into shell"})

    if not has_non_root_user:
        findings.append({"id": "DF001", "severity": "CRITICAL", "cwe": "CWE-250", "line": "1", "detail": "No non-root USER directive configured"})

    return {"file": str(path), "finding_count": len(findings), "findings": findings}


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("Dockerfile")
    print(json.dumps(inspect_dockerfile(target), indent=2))
