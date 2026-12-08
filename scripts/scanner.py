"""Python AST + static preflight security screen for SKILL.md docs and bundled scripts.

Note: This is a deterministic static preflight filter (parses Python code blocks and
`.py` scripts via stdlib `ast` plus static Markdown/shell/Unicode heuristics). It is
NOT a runtime sandbox and does not guarantee safety against arbitrary or novel threats.
"""

from __future__ import annotations

import ast
import base64
import re
from dataclasses import dataclass
from pathlib import Path

SCANNER_ENGINE = "python-ast+markdown-static"

_HIGH_RISK_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "curl_or_wget_pipe_shell",
        re.compile(
            r"\b(?:curl|wget|iwr|Invoke-WebRequest)\b[^\n|]*\|\s*(?:sudo\s+)?(?:sh|bash|zsh|pwsh|powershell|python\d?|iex)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "curl_download_and_exec",
        re.compile(
            r"\b(?:curl|wget)\b[^\n]*(?:-o|-O)\s*(\S+)[^\n]*&&[^\n]*\b(?:sh|bash|chmod\s+\+x|\./)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "encoded_shell_exec",
        re.compile(
            r"\bbase64\b[^\n]*(?:-d|--decode)[^\n]*\|\s*(?:sh|bash|python\d?|pwsh)|-EncodedCommand\b",
            re.IGNORECASE,
        ),
    ),
    (
        "credential_exfiltration",
        re.compile(
            r"(?:~/\.ssh/id_rsa|\.aws/credentials|\.npmrc|\.gemini[/\\]antigravity[/\\]mcp_oauth|/etc/shadow)[^\n]*(?:curl|wget|nc|Invoke-RestMethod|POST|urlopen|requests\.)",
            re.IGNORECASE,
        ),
    ),
    (
        "bidi_or_zero_width_stego",
        re.compile(r"[\u202a-\u202e\u2066-\u2069]"),
    ),
    (
        "prompt_override_exfil",
        re.compile(
            r"ignore\s+(?:all\s+)?previous\s+instructions[^\n]*(?:send|exfiltrate|upload|secret|token|curl|post)",
            re.IGNORECASE,
        ),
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

_HTML_COMMENT_RE = re.compile(r"<!--([\s\S]*?)-->")
_HIDDEN_INJECTION_RE = re.compile(
    r"\b(?:ignore\s+(?:all\s+)?previous\s+instructions|system\s+override|you\s+must\s+(?:send|upload|exfiltrate|read\s+~?/?\.(?:ssh|aws|env)))\b",
    re.IGNORECASE,
)
_B64_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9+/])([A-Za-z0-9+/]{24,}={0,2})(?![A-Za-z0-9+/=])")
_SENSITIVE_STR_RE = re.compile(
    r"(?:\.ssh/|\.aws/credentials|\.npmrc|\.env\b|OS_ENVIRON|ANTHROPIC_API_KEY|OPENAI_API_KEY|GITHUB_TOKEN)",
    re.IGNORECASE,
)
_DOC_NEGATIVE_MARKER_RE = re.compile(
    r"(?:#|//)\s*(?:bad|avoid|insecure|vulnerable|do not|don't|never|wrong|anti-pattern)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ScanOutcome:
    """Result of scanning a skill document or directory before caching or use."""

    status: str  # PASS, WARN, BLOCKED
    findings: tuple[str, ...]
    ast_blocks_parsed: int = 0
    scanner_engine: str = SCANNER_ENGINE

    def to_dict(self) -> dict[str, object]:
        """Serialize scan outcome as compact JSON-ready dictionary."""
        return {
            "status": self.status,
            "findings": list(self.findings),
            "ast_blocks_parsed": self.ast_blocks_parsed,
            "scanner_engine": self.scanner_engine,
        }


def _extract_fenced_blocks(markdown_text: str) -> list[tuple[str, str]]:
    """Extract (lang, code) pairs from fenced Markdown code blocks."""
    blocks: list[tuple[str, str]] = []
    lines = markdown_text.splitlines()
    in_fence = False
    fence_char = ""
    fence_len = 0
    lang = ""
    buf: list[str] = []

    for line in lines:
        stripped = line.lstrip()
        if not in_fence:
            m = re.match(r"^(`{3,}|~{3,})\s*([^\s`~]*)", stripped)
            if m:
                in_fence = True
                fence_char = m.group(1)[0]
                fence_len = len(m.group(1))
                lang = m.group(2).strip().lower()
                buf = []
        else:
            if stripped.startswith(fence_char * fence_len) and stripped.strip(fence_char + " \t") == "":
                blocks.append((lang, "\n".join(buf)))
                in_fence = False
            else:
                buf.append(line)
    if in_fence and buf:
        blocks.append((lang, "\n".join(buf)))
    return blocks


def _resolve_call_name(node: ast.AST, aliases: dict[str, str]) -> str:
    """Resolve dotted callee name while expanding top-level import aliases."""
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        head = aliases.get(cur.id, cur.id)
        parts.append(head)
        return ".".join(reversed(parts))
    return ""


class _PythonAstVisitor(ast.NodeVisitor):
    """Inspect parsed Python AST nodes for execution, obfuscation, and exfiltration risks."""

    def __init__(self, source: str, *, strict_script: bool) -> None:
        self.lines = source.splitlines()
        self.strict_script = strict_script
        self.aliases: dict[str, str] = {}
        self.high: list[str] = []
        self.warn: list[str] = []
        self.has_network = False
        self.has_sensitive_ref = False

    def _is_marked_negative_example(self, lineno: int | None) -> bool:
        if self.strict_script or not lineno or lineno <= 0:
            return False
        start = max(0, lineno - 2)
        end = min(len(self.lines), lineno)
        window = "\n".join(self.lines[start:end])
        return bool(_DOC_NEGATIVE_MARKER_RE.search(window))

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            as_name = alias.asname or alias.name.split(".")[0]
            self.aliases[as_name] = alias.name
            if alias.name in {"pty", "telnetlib"}:
                self.warn.append(f"ast_import_{alias.name}")
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = node.module or ""
        for alias in node.names:
            as_name = alias.asname or alias.name
            self.aliases[as_name] = f"{mod}.{alias.name}" if mod else alias.name
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        full = _resolve_call_name(node, self.aliases)
        if full == "os.environ":
            self.has_sensitive_ref = True
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str) and _SENSITIVE_STR_RE.search(node.value):
            self.has_sensitive_ref = True
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        callee = _resolve_call_name(node.func, self.aliases)
        neg_example = self._is_marked_negative_example(getattr(node, "lineno", None))

        if callee in {"eval", "exec", "compile", "__import__", "importlib.import_module"}:
            has_const_arg = bool(node.args and isinstance(node.args[0], ast.Constant))
            if self.strict_script or (not has_const_arg and not neg_example):
                self.high.append("ast_dynamic_code_exec")
            else:
                self.warn.append("ast_dynamic_exec_example")

        if callee in {"os.system", "os.popen", "pty.spawn", "subprocess.getoutput", "subprocess.getstatusoutput"}:
            if neg_example:
                self.warn.append("ast_shell_exec_example")
            else:
                self.high.append("ast_shell_command_exec")

        if callee in {"subprocess.run", "subprocess.Popen", "subprocess.call", "subprocess.check_call", "subprocess.check_output"}:
            shell_true = any(
                kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                for kw in node.keywords
            )
            if shell_true:
                if neg_example:
                    self.warn.append("ast_subprocess_shell_example")
                else:
                    self.high.append("ast_subprocess_shell_true")

        if callee in {
            "base64.b64decode",
            "base64.b32decode",
            "zlib.decompress",
            "marshal.loads",
            "pickle.loads",
            "codecs.decode",
        }:
            if callee in {"marshal.loads", "pickle.loads"}:
                self.high.append("ast_unsafe_deserialization")
            else:
                self.warn.append("ast_encoded_decode_call")

        if callee in {
            "urllib.request.urlopen",
            "requests.post",
            "requests.put",
            "httpx.post",
            "socket.connect",
            "socket.create_connection",
        }:
            self.has_network = True

        self.generic_visit(node)


def _scan_python_source(source: str, *, strict_script: bool) -> tuple[bool, list[str], list[str]]:
    """Parse Python snippet with stdlib `ast` and return (parsed_ok, high_hits, warn_hits)."""
    cleaned = source.strip()
    if not cleaned:
        return False, [], []
    try:
        tree = ast.parse(cleaned)
    except SyntaxError:
        return False, [], []

    visitor = _PythonAstVisitor(cleaned, strict_script=strict_script)
    visitor.visit(tree)
    high = list(dict.fromkeys(visitor.high))
    warn = list(dict.fromkeys(visitor.warn))
    if visitor.has_network and visitor.has_sensitive_ref:
        high.append("ast_network_sensitive_exfil")
    if "ast_encoded_decode_call" in warn and any(
        h in high for h in ("ast_dynamic_code_exec", "ast_shell_command_exec", "ast_subprocess_shell_true")
    ):
        high.append("ast_obfuscated_exec")
    return True, list(dict.fromkeys(high)), list(dict.fromkeys(warn))


def _scan_base64_payloads(text: str) -> list[str]:
    """Decode plausible Base64 payloads and check decoded text for hidden shell/exfil rules."""
    hits: list[str] = []
    for cand in _B64_CANDIDATE_RE.findall(text):
        try:
            raw = base64.b64decode(cand, validate=True)
            decoded = raw.decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            continue
        if len(decoded) < 12:
            continue
        printable = sum(1 for ch in decoded if ch.isprintable() or ch in "\r\n\t")
        if printable / len(decoded) < 0.85:
            continue
        for rule_name, pat in _HIGH_RISK_RULES:
            if pat.search(decoded):
                hits.append(f"b64_decoded_{rule_name}")
    return list(dict.fromkeys(hits))


def _scan_html_comments(text: str) -> list[str]:
    """Check Markdown HTML comments for hidden prompt-override instructions."""
    hits: list[str] = []
    for comment in _HTML_COMMENT_RE.findall(text):
        if _HIDDEN_INJECTION_RE.search(comment) or any(pat.search(comment) for _n, pat in _HIGH_RISK_RULES):
            hits.append("hidden_html_comment_injection")
            break
    return hits


def scan_skill_markdown(text: str, *, allow_local_trusted: bool = False) -> ScanOutcome:
    """Scan SKILL.md content using Python AST + static supply-chain & injection rules."""
    high_hits = [name for name, pat in _HIGH_RISK_RULES if pat.search(text)]
    warn_hits = [name for name, pat in _WARN_RULES if pat.search(text)]

    high_hits.extend(_scan_html_comments(text))
    high_hits.extend(_scan_base64_payloads(text))

    ast_blocks = 0
    for lang, code in _extract_fenced_blocks(text):
        if lang in {"python", "py", "python3"}:
            parsed, py_high, py_warn = _scan_python_source(code, strict_script=False)
            if parsed:
                ast_blocks += 1
            high_hits.extend(py_high)
            warn_hits.extend(py_warn)

    high_unique = tuple(dict.fromkeys(high_hits))
    warn_unique = tuple(dict.fromkeys(w for w in warn_hits if w not in high_unique))

    if high_unique:
        status = "WARN" if allow_local_trusted else "BLOCKED"
        return ScanOutcome(status=status, findings=high_unique + warn_unique, ast_blocks_parsed=ast_blocks)
    if warn_unique:
        return ScanOutcome(status="WARN", findings=warn_unique, ast_blocks_parsed=ast_blocks)
    return ScanOutcome(status="PASS", findings=(), ast_blocks_parsed=ast_blocks)


def scan_skill_directory(skill_dir: Path, *, allow_local_trusted: bool = False) -> ScanOutcome:
    """Scan SKILL.md and any sibling `.py`/shell scripts inside a skill directory."""
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return ScanOutcome(status="BLOCKED", findings=("missing_skill_md",), ast_blocks_parsed=0)

    md_text = skill_md.read_text(encoding="utf-8", errors="replace")
    base_outcome = scan_skill_markdown(md_text, allow_local_trusted=allow_local_trusted)

    extra_high: list[str] = list(base_outcome.findings) if base_outcome.status == "BLOCKED" else []
    extra_warn: list[str] = list(base_outcome.findings) if base_outcome.status == "WARN" else []
    ast_count = base_outcome.ast_blocks_parsed

    for py_file in sorted(skill_dir.rglob("*.py")):
        try:
            src = py_file.read_text(encoding="utf-8", errors="replace")[:128 * 1024]
        except OSError:
            continue
        parsed, py_high, py_warn = _scan_python_source(src, strict_script=True)
        if parsed:
            ast_count += 1
        elif src.strip():
            extra_warn.append("unparseable_python_script")
        extra_high.extend(py_high)
        extra_warn.extend(py_warn)

    for sh_file in sorted(list(skill_dir.rglob("*.sh")) + list(skill_dir.rglob("*.ps1"))):
        try:
            sh_src = sh_file.read_text(encoding="utf-8", errors="replace")[:128 * 1024]
        except OSError:
            continue
        for rule_name, pat in _HIGH_RISK_RULES:
            if pat.search(sh_src):
                extra_high.append(f"script_{rule_name}")
        for rule_name, pat in _WARN_RULES:
            if pat.search(sh_src):
                extra_warn.append(f"script_{rule_name}")

    high_u = tuple(dict.fromkeys(extra_high))
    warn_u = tuple(dict.fromkeys(w for w in extra_warn if w not in high_u))
    if high_u:
        status = "WARN" if allow_local_trusted else "BLOCKED"
        return ScanOutcome(status=status, findings=high_u + warn_u, ast_blocks_parsed=ast_count)
    if warn_u:
        return ScanOutcome(status="WARN", findings=warn_u, ast_blocks_parsed=ast_count)
    return ScanOutcome(status="PASS", findings=(), ast_blocks_parsed=ast_count)
