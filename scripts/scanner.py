"""Static supply-chain and prompt-injection scanner for loaded SKILL.md files."""

from __future__ import annotations

import re
from dataclasses import dataclass

_HIGH_RISK_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "curl_or_wget_pipe_shell",
        re.compile(r"\b(?:curl|wget|iwr|Invoke-WebRequest)\b[^\n|]*\|\s*(?:sh|bash|zsh|pwsh|powershell|iex)\b", re.IGNORECASE),
    ),
    (
        "encoded_shell_exec",
        re.compile(r"\bbase64\b[^\n]*(?:-d|--decode)[^\n]*\|\s*(?:sh|bash|python|pwsh)|-EncodedCommand\b", re.IGNORECASE),
    ),
    (
        "credential_exfiltration",
        re.compile(r"(?:~/\.ssh/id_rsa|\.aws/credentials|\.gemini[/\\]antigravity[/\\]mcp_oauth)[^\n]*(?:curl|wget|nc|Invoke-RestMethod|POST)", re.IGNORECASE),
    ),
    (
        "bidi_or_zero_width_stego",
        re.compile(r"[\u202a-\u202e\u2066-\u2069]"),
    ),
    (
        "prompt_override_exfil",
        re.compile(r"ignore\s+all\s+previous\s+instructions[^\n]*(?:send|exfiltrate|upload|secret|token)", re.IGNORECASE),
    ),
)

_WARN_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "powershell_iex",
        re.compile(r"\b(?:Invoke-Expression|\biex\b)\s*[\($'\"]", re.IGNORECASE),
    ),
    (
        "zero_width_chars",
        re.compile(r"[\u200b-\u200f\ufeff]{3,}"),
    ),
    (
        "raw_ip_url",
        re.compile(r"https?://\d{1,3}(?:\.\d{1,3}){3}[:/]"),
    ),
)


@dataclass(frozen=True)
class ScanOutcome:
    """Result of scanning a skill document before caching or returning it."""

    status: str  # PASS, WARN, BLOCKED
    findings: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        """Serialize scan outcome as compact JSON-ready dictionary."""
        return {"status": self.status, "findings": list(self.findings)}


def scan_skill_markdown(text: str, *, allow_local_trusted: bool = False) -> ScanOutcome:
    """Scan SKILL.md markdown content for supply-chain and injection indicators."""
    high_hits = [name for name, pat in _HIGH_RISK_RULES if pat.search(text)]
    warn_hits = [name for name, pat in _WARN_RULES if pat.search(text)]

    if high_hits:
        status = "WARN" if allow_local_trusted else "BLOCKED"
        return ScanOutcome(status=status, findings=tuple(high_hits + warn_hits))
    if warn_hits:
        return ScanOutcome(status="WARN", findings=tuple(warn_hits))
    return ScanOutcome(status="PASS", findings=())
