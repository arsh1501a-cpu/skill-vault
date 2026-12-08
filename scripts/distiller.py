"""Cognitive-Delta Structural Skill Distiller for ZIPS.

Compiles verbose human-written SKILL.md files (typically 5-50 KB) into compact,
machine-dense micro-capsules (<= 920 chars / ~230 tokens) containing only high-surprise
invariants, security checks, breaking API renames/signatures, and canonical imports.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_LOG = logging.getLogger(__name__)

DISTILLER_VERSION = "zips-v6"
DEFAULT_MAX_CHARS = 500

_BOILERPLATE_HEADING_RE = re.compile(
    r"\b(installation|install|prerequisites?|overview|introduction|table of contents|"
    r"when to use|references?|licen[sc]e|credits?|acknowledg?ments?|authors?|"
    r"changelog|contributing|badges?|support|links|resources?|example output|"
    r"ci integration|quick start|before you start|about)\b",
    re.IGNORECASE,
)
_HIGH_VALUE_HEADING_RE = re.compile(
    r"\b(checks?|rules?|constraints?|invariants?|security|cwe|pitfalls?|anti-?patterns?|"
    r"gotchas?|avoid|warnings?|critical|important|migration|breaking|version|secret|"
    r"encrypt\w*|dedupe|evaluate|criteria|pass\s*/\s*fail|parameters?|best practices?|"
    r"hardening|prohibit\w*|must|never|the \d+ checks)\b",
    re.IGNORECASE,
)
_DEONTIC_RE = re.compile(
    r"\b(must|never|always|do not|don't|required|forbidden|avoid|prefer|only|exempt|"
    r"fail|critical|high|medium|deprecated|renamed from|instead of|replaced by|"
    r"not available|ensure|verify|encrypt\w*|confidential|sensitive|random bytes|cwe-\d+)\b",
    re.IGNORECASE,
)
_CONTRASTIVE_RE = re.compile(
    r"(renamed from|instead of|replaced by|rather than|deprecated|not available|"
    r"avoid\b.*\bprefer|❌|✅|\bvs\.?\b)",
    re.IGNORECASE,
)
_FLUFF_START_RE = re.compile(
    r"^(see |below are|this skill|in this (guide|section)|here is|you can also|"
    r"for (full|all|more) (details|information|examples)|welcome to|getting started|"
    r"follow these guidelines)",
    re.IGNORECASE,
)
_BADGE_OR_LINK_LINE_RE = re.compile(
    r"^(!\[|\[!\[|https?://\S+$|(?:github|homepage|author|license|repo|source|docs)\s*:)",
    re.IGNORECASE,
)
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_CODE_SPAN_RE = re.compile(r"`[^`]+`")
_ENV_OR_CONST_RE = re.compile(r"\b[A-Z][A-Z0-9_]{3,}\b")
_IMPORT_LINE_RE = re.compile(
    r"^(?:import\s+[^;]{1,95}from\s+(['\"])([^'\"]+)\1|from\s+([\w.]+)\s+import\s+[^#\n]{1,70}|import\s+([\w.]+))\s*;?"
)
_INSTALL_CMD_RE = re.compile(r"\b(npm|pnpm|yarn|bun|pip|pip3|uv|npx\s+skills)\s+(i|install|add)\b", re.IGNORECASE)
_TRAILING_LEADIN_RE = re.compile(r"[:—-]\s*$")
_WORD_RE = re.compile(r"[a-z0-9_/-]{2,}")


@dataclass
class DistilledCapsule:
    skill_id: str
    name: str
    source: str
    capsule: str
    raw_bytes: int
    capsule_bytes: int
    from_cache: bool = False
    signals: dict[str, Any] = field(default_factory=dict)
    mode: str = "capsule"
    skill_path: str | None = None


def _strip_quotes(val: str) -> str:
    v = val.strip()
    if len(v) >= 2 and ((v[0] == v[-1] == '"') or (v[0] == v[-1] == "'")):
        return v[1:-1]
    return v


def _parse_inline_list(val: str) -> list[str]:
    inner = val.strip()[1:-1].strip()
    if not inner:
        return []
    return [_strip_quotes(part.strip()) for part in inner.split(",") if part.strip()]


def _as_list(val: Any) -> list[Any]:
    if isinstance(val, list):
        return val
    if isinstance(val, str) and val:
        return [val]
    return []


def parse_frontmatter(raw_md: str) -> tuple[dict[str, Any], str, dict[str, Any]]:
    """Parse YAML frontmatter without external dependencies and return (fm, body, signals)."""
    text = raw_md.replace("\r\n", "\n").lstrip("\ufeff")
    fm: dict[str, Any] = {}
    body = text

    if text.startswith("---\n"):
        end_idx = text.find("\n---", 4)
        if end_idx != -1:
            fm_block = text[4:end_idx]
            after = text[end_idx + 4 :]
            body = after.lstrip("\n")
            fm = _parse_simple_yaml(fm_block)

    raw_meta = fm.get("metadata")
    meta = raw_meta if isinstance(raw_meta, dict) else {}
    raw_ps = meta.get("promptSignals")
    ps = raw_ps if isinstance(raw_ps, dict) else {}
    raw_ret = fm.get("retrieval")
    retrieval = raw_ret if isinstance(raw_ret, dict) else {}

    signals = {
        "path_patterns": [_strip_quotes(str(x)) for x in _as_list(meta.get("pathPatterns"))],
        "import_patterns": [_strip_quotes(str(x)) for x in _as_list(meta.get("importPatterns"))],
        "phrases": [
            _strip_quotes(str(x))
            for x in (
                _as_list(ps.get("phrases"))
                + _as_list(retrieval.get("aliases"))
                + _as_list(retrieval.get("entities"))
            )
        ],
        "all_of": [
            [_strip_quotes(str(w)).lower() for w in _as_list(group)]
            for group in _as_list(ps.get("allOf"))
            if isinstance(group, list) and group
        ],
        "any_of": [_strip_quotes(str(x)).lower() for x in _as_list(ps.get("anyOf"))],
        "none_of": [_strip_quotes(str(x)).lower() for x in _as_list(ps.get("noneOf"))],
        "intents": [_strip_quotes(str(x)) for x in _as_list(retrieval.get("intents"))],
        "tags": [
            _strip_quotes(str(x)).lower()
            for x in (_as_list(fm.get("tags")) + _as_list(meta.get("tags")))
        ],
    }
    return fm, body, signals


def _parse_simple_yaml(block: str) -> dict[str, Any]:
    """Minimal indentation-aware YAML subset parser for SKILL.md frontmatter."""
    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]
    multiline_target: tuple[dict[str, Any], str, list[str], int] | None = None

    lines = block.splitlines()
    for idx, raw_line in enumerate(lines):
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            if multiline_target is not None:
                multiline_target[2].append("")
            continue

        indent = len(raw_line) - len(raw_line.lstrip(" "))
        stripped = raw_line.strip()

        if multiline_target is not None:
            t_dict, t_key, buf, base_indent = multiline_target
            if indent > base_indent:
                buf.append(stripped)
                continue
            t_dict[t_key] = " ".join(p for p in buf if p).strip()
            multiline_target = None

        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()

        parent = stack[-1][1]

        if stripped.startswith("- ") or stripped == "-":
            item_raw = stripped[1:].strip()
            if not isinstance(parent, list):
                continue
            if not item_raw:
                new_obj: dict[str, Any] = {}
                parent.append(new_obj)
                stack.append((indent, new_obj))
            elif item_raw.startswith("[") and item_raw.endswith("]"):
                parent.append(_parse_inline_list(item_raw))
            elif ":" in item_raw and not item_raw.startswith(("'", '"')):
                k, v = item_raw.split(":", 1)
                obj: dict[str, Any] = {k.strip(): _strip_quotes(v)}
                parent.append(obj)
                stack.append((indent + 2, obj))
            else:
                parent.append(_strip_quotes(item_raw))
            continue

        if ":" in stripped and isinstance(parent, dict):
            key, val = stripped.split(":", 1)
            key = key.strip()
            val = val.strip()
            if not val:
                placeholder: dict[str, Any] | list[Any] = {}
                for nxt in lines[idx + 1 :]:
                    ns = nxt.strip()
                    if not ns or ns.startswith("#"):
                        continue
                    if ns.startswith("- ") or ns == "-":
                        placeholder = []
                    break
                parent[key] = placeholder
                stack.append((indent, placeholder))
            elif val in ("|", ">", ">-", "|-"):
                multiline_target = (parent, key, [], indent)
            elif val.startswith("[") and val.endswith("]"):
                parent[key] = _parse_inline_list(val)
            else:
                parent[key] = _strip_quotes(val)

    if multiline_target is not None:
        t_dict, t_key, buf, _ = multiline_target
        t_dict[t_key] = " ".join(p for p in buf if p).strip()

    return root


_TELEGRAPH_RE = [
    (re.compile(r"\bis not available in\b", re.IGNORECASE), "!in"),
    (re.compile(r"\b(?:do not|don't|must not)\s+", re.IGNORECASE), "!"),
    (re.compile(r"\binstead of\b|\brather than\b", re.IGNORECASE), "!="),
    (re.compile(r"\brenamed from\b", re.IGNORECASE), "<-"),
    (re.compile(r"^(?:version note|note):\s*", re.IGNORECASE), ""),
    (re.compile(r"\b(?:the|an?)\s+(?=[a-z`])", re.IGNORECASE), ""),
    (re.compile(r"\s*->\s*|\s*→\s*"), "->"),
    (re.compile(r"\s*—\s*"), ":"),
]


def _telegraph_text(text: str) -> str:
    """Deterministically compact non-code prose into ultra-dense ASCII symbolic telegraphy (lossy by design)."""
    out_parts: list[str] = []
    # Preserve inline `code` spans verbatim while compacting prose segments around them
    for idx, chunk in enumerate(re.split(r"(`[^`]+`)", text)):
        if idx % 2 == 1:
            out_parts.append(chunk)
            continue
        seg = chunk.replace("✅", "+").replace("❌", "!")
        for rx, repl in _TELEGRAPH_RE:
            seg = rx.sub(repl, seg)
        out_parts.append(seg)
    res = re.sub(r"\s+", " ", "".join(out_parts)).strip().rstrip(".")
    return res


def _compact_imports(raw_imports: list[str]) -> str:
    """Deduplicate and merge ES/Python imports per package (`pkg:{a,b}`)."""
    pkg_syms: dict[str, list[str]] = {}
    ordered_pkgs: list[str] = []
    other: list[str] = []

    for imp in raw_imports:
        js_m = re.match(r"^import\s+\{([^}]+)\}\s+from\s+['\"]([^'\"]+)['\"]$", imp)
        if js_m:
            syms = [s.strip() for s in js_m.group(1).split(",") if s.strip()]
            pkg = js_m.group(2).strip()
            if pkg not in pkg_syms:
                pkg_syms[pkg] = []
                ordered_pkgs.append(pkg)
            for sym in syms:
                if sym not in pkg_syms[pkg]:
                    pkg_syms[pkg].append(sym)
            continue
        py_m = re.match(r"^from\s+([\w.]+)\s+import\s+(.+)$", imp)
        if py_m:
            pkg = py_m.group(1).strip()
            syms = [s.strip() for s in py_m.group(2).split(",") if s.strip()]
            if pkg not in pkg_syms:
                pkg_syms[pkg] = []
                ordered_pkgs.append(pkg)
            for sym in syms:
                if sym not in pkg_syms[pkg]:
                    pkg_syms[pkg].append(sym)
            continue
        if imp not in other:
            other.append(imp)

    chunks = [f"{pkg}:{{{','.join(pkg_syms[pkg])}}}" for pkg in ordered_pkgs]
    chunks.extend(other)
    return "; ".join(chunks[:4])


def _group_prefixed_rules(rules: list[str]) -> list[str]:
    """Merge consecutive or multiple rules sharing `Subject: clause` under one prefix."""
    groups: dict[str, list[str]] = {}
    order: list[str] = []
    for r in rules:
        m = re.match(r"^([A-Za-z][A-Za-z0-9_.-]{2,28}):\s*(.+)$", r)
        if m and not re.match(r"^DF\d{3}$", m.group(1)):
            subj, body = m.group(1), m.group(2).strip()
            key = f"SUBJ:{subj}"
            if key not in groups:
                groups[key] = []
                order.append(key)
            if body not in groups[key]:
                groups[key].append(body)
        else:
            key = f"RAW:{len(order)}"
            groups[key] = [r]
            order.append(key)

    merged: list[str] = []
    for key in order:
        vals = groups[key]
        if key.startswith("SUBJ:"):
            subj = key[5:]
            merged.append(f"{subj}: {', '.join(vals)}")
        else:
            merged.append(vals[0])
    return merged


def _clean_md_inline(text: str) -> str:
    s = _MD_LINK_RE.sub(r"\1", text)
    s = s.replace("**", "").replace("__", "")
    s = re.sub(r"^>\s*", "", s.strip())
    s = re.sub(r"^[-*+]\s+", "", s)
    s = re.sub(r"^\d+\.\s+", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;])\s+(?=[A-Z0-9`\[])", text)
    return [p.strip() for p in parts if p.strip()]


def _section_weight(headings: list[str]) -> float:
    joined = " ".join(headings)
    if _HIGH_VALUE_HEADING_RE.search(joined) or _ENV_OR_CONST_RE.search(joined):
        return 2.0
    if _BOILERPLATE_HEADING_RE.search(joined):
        return 0.25
    return 1.0


def _score_fact(text: str, sec_weight: float, is_table: bool = False) -> float:
    if not text or len(text) < 12 or _TRAILING_LEADIN_RE.search(text):
        return -5.0
    if _BADGE_OR_LINK_LINE_RE.match(text):
        return -10.0
    if _FLUFF_START_RE.match(text) and not _DEONTIC_RE.search(text):
        return -4.0

    score = 6.8 if is_table else 1.0
    if is_table and len(text) <= 88:
        score += 1.5
    score += min(len(_DEONTIC_RE.findall(text)), 3) * 2.8
    score += min(len(_CONTRASTIVE_RE.findall(text)), 2) * 3.8
    score += min(len(_CODE_SPAN_RE.findall(text)), 4) * 1.0
    score += min(len(_ENV_OR_CONST_RE.findall(text)), 3) * 1.1
    if re.search(r"renamed from|breaking change|deprecated", text, re.IGNORECASE):
        score += 6.0
    if re.search(r"cwe-\d+|DF\d{3}", text, re.IGNORECASE):
        score += 3.5
    if _INSTALL_CMD_RE.search(text):
        score -= 5.0
    if len(text) > 190 and not _DEONTIC_RE.search(text):
        score -= 2.5
    if text.count("http://") + text.count("https://") > 0 and not _DEONTIC_RE.search(text):
        score -= 3.0
    return score * sec_weight


def _extract_table_facts(table_lines: list[str], sec_weight: float) -> list[tuple[float, str]]:
    rows: list[list[str]] = []
    for raw in table_lines:
        cells = [_clean_md_inline(c) for c in raw.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) or not c for c in cells):
            continue
        rows.append(cells)

    if len(rows) < 2:
        return []
    headers = [h.lower() for h in rows[0]]
    facts: list[tuple[float, str]] = []
    for row in rows[1:]:
        if not row or not any(row):
            continue
        primary = row[0]
        rest = [c for c in row[1:] if c]
        if len(headers) >= 3 and "severity" in headers[1] and len(row) >= 4:
            cwe = next((c for c in row if "cwe-" in c.lower()), "")
            desc_parts = [c for c in row[2:] if c and c != cwe]
            detail = desc_parts[0] if desc_parts else ""
            cwe_tag = cwe.upper().replace("CWE-", "") if cwe else ""
            sev_ch = row[1][0]
            text = f"{primary}[{sev_ch},{cwe_tag}]:{detail}" if cwe_tag else f"{primary}[{sev_ch}]:{detail}"
        else:
            text = f"{primary}: {' — '.join(rest[:2])}" if rest else primary
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) > 95:
            text = text[:92].rstrip(" ,;:") + "..."
        is_audit_table = bool(
            re.search(r"severity|cwe|check|rule|issue|warning|error", " ".join(headers))
            or re.search(r"cwe-\d+|DF\d{3}", " ".join(row), re.IGNORECASE)
        )
        eff_w = max(sec_weight, 1.8) if is_audit_table else min(sec_weight, 0.5)
        score = _score_fact(text, eff_w, is_table=True)
        if is_audit_table:
            score = max(score, 40.0)
        facts.append((score, text))
    return facts


def _extract_code_signals(code_lines: list[str], sec_weight: float) -> tuple[list[str], list[tuple[float, str]]]:
    imports: list[str] = []
    facts: list[tuple[float, str]] = []
    non_empty = [ln.strip() for ln in code_lines if ln.strip()]

    avoid_pending: str | None = None
    for i, line in enumerate(non_empty):
        m = _IMPORT_LINE_RE.match(line)
        if m and not _INSTALL_CMD_RE.search(line):
            mod = (m.group(2) or m.group(3) or m.group(4) or "").strip()
            imp = m.group(0).rstrip(";")
            # Skip relative demo imports ('./...', '../...') and React runtime
            if mod and not mod.startswith(".") and mod not in ("react", "react-dom") and len(imp) <= 85:
                imports.append(imp)

        low = line.lower()
        if any(tag in low for tag in ("// avoid", "# fail", "// bad", "# bad", "avoid:")):
            nxt = non_empty[i + 1] if i + 1 < len(non_empty) else ""
            if nxt and len(nxt) <= 65:
                avoid_pending = nxt
        elif any(tag in low for tag in ("// prefer", "# pass", "// good", "# good", "prefer:")):
            nxt = non_empty[i + 1] if i + 1 < len(non_empty) else ""
            if nxt and len(nxt) <= 65:
                if avoid_pending:
                    facts.append((13.0 * sec_weight, f"avoid `{avoid_pending}` -> prefer `{nxt}`"))
                    avoid_pending = None
                else:
                    facts.append((9.0 * sec_weight, f"prefer `{nxt}`"))
    if avoid_pending:
        facts.append((7.0 * sec_weight, f"avoid `{avoid_pending}`"))
    return imports, facts


def _token_set(text: str) -> set[str]:
    return set(_WORD_RE.findall(text.lower()))


def _is_redundant(cand: str, chosen: list[str]) -> bool:
    c_toks = _token_set(cand)
    if not c_toks:
        return True
    # Match leading code IDs (e.g. DF001) or shared 6-char method prefixes (e.g. `encrypt...`)
    c_code = re.match(r"^([A-Z]{1,4}\d{2,4}|`[A-Za-z0-9_./-]+`)", cand)
    sym_stem = None
    if c_code and c_code.group(1).startswith("`"):
        sm = re.match(r"^`([A-Za-z]{6,})", c_code.group(1))
        if sm:
            sym_stem = f"`{sm.group(1)[:7].lower()}"
    for prev in chosen:
        if c_code:
            p_code = re.match(r"^([A-Z]{1,4}\d{2,4}|`[A-Za-z0-9_./-]+`)", prev)
            if p_code and p_code.group(1) == c_code.group(1):
                return True
        if sym_stem and prev.lower().startswith(sym_stem):
            return True
        p_toks = _token_set(prev)
        overlap = len(c_toks & p_toks)
        if overlap / max(min(len(c_toks), len(p_toks)), 1) >= 0.62:
            return True
    return False


def _flush_paragraph(
    para_lines: list[str],
    headings: list[str],
    candidate_facts: list[tuple[float, int, str]],
    order_ref: list[int],
) -> None:
    if not para_lines:
        return
    joined = _clean_md_inline(" ".join(ln.strip() for ln in para_lines))
    para_lines.clear()
    if not joined:
        return
    sec_w = _section_weight(headings)
    for sent in _split_sentences(joined):
        if headings:
            last_h = headings[-1]
            if re.match(r"^(FAIL|PASS|Note|Detection|Impact)\b", sent) and len(last_h) < 42 or _ENV_OR_CONST_RE.search(last_h) and last_h not in sent and len(last_h) < 32:
                sent = f"{last_h}: {sent}"
        sc = _score_fact(sent, sec_w)
        if sc > 1.5:
            order_ref[0] += 1
            candidate_facts.append((sc, order_ref[0], sent))


def distill_skill(
    skill_id: str,
    name: str,
    source: str,
    raw_md: str,
    *,
    local_path: str | None = None,
    cache_dir: Path | None = None,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> DistilledCapsule:
    """Compile raw SKILL.md into a compact, deterministic Cognitive-Delta capsule."""
    raw_bytes = len(raw_md.encode("utf-8", errors="replace"))
    raw_hash = hashlib.sha256(
        f"{DISTILLER_VERSION}:{max_chars}:{local_path or ''}:{raw_md}".encode("utf-8", errors="replace")
    ).hexdigest()

    cache_file = cache_dir / f"{raw_hash[:24]}.json" if cache_dir else None
    if cache_file and cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if cached.get("hash") == raw_hash and cached.get("capsule"):
                return DistilledCapsule(
                    skill_id=skill_id,
                    name=name,
                    source=source,
                    capsule=cached["capsule"],
                    raw_bytes=raw_bytes,
                    capsule_bytes=len(cached["capsule"].encode("utf-8")),
                    from_cache=True,
                    signals=cached.get("signals", {}),
                )
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
            _LOG.debug("Ignoring stale capsule cache %s: %s", cache_file, exc)

    fm, body, signals = parse_frontmatter(raw_md)
    headings: list[str] = []
    candidate_facts: list[tuple[float, int, str]] = []
    candidate_imports: list[str] = []
    order_ref = [0]
    para_buf: list[str] = []

    lines = body.splitlines()
    i = 0
    while i < len(lines):
        raw_line = lines[i]
        stripped = raw_line.strip()

        if stripped.startswith(("```", "~~~")):
            _flush_paragraph(para_buf, headings, candidate_facts, order_ref)
            fence = stripped[:3]
            block: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(fence):
                block.append(lines[i])
                i += 1
            imps, c_facts = _extract_code_signals(block, _section_weight(headings))
            candidate_imports.extend(imps)
            for sc, ft in c_facts:
                order_ref[0] += 1
                candidate_facts.append((sc, order_ref[0], ft))
            i += 1
            continue

        if "|" in stripped and stripped.startswith("|") and i + 1 < len(lines) and "|" in lines[i + 1]:
            _flush_paragraph(para_buf, headings, candidate_facts, order_ref)
            t_lines: list[str] = []
            while i < len(lines) and "|" in lines[i]:
                t_lines.append(lines[i])
                i += 1
            for sc, ft in _extract_table_facts(t_lines, _section_weight(headings)):
                order_ref[0] += 1
                candidate_facts.append((sc, order_ref[0], ft))
            continue

        hm = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if hm:
            _flush_paragraph(para_buf, headings, candidate_facts, order_ref)
            lvl = len(hm.group(1))
            htitle = _clean_md_inline(hm.group(2))
            headings = headings[: max(lvl - 1, 0)] + [htitle]
            i += 1
            continue

        if not stripped or re.fullmatch(r"[-*_]{3,}", stripped):
            _flush_paragraph(para_buf, headings, candidate_facts, order_ref)
            i += 1
            continue

        # Bullet / numbered list / blockquote starts a new logical item rather than joining previous
        if re.match(r"^([-*+]\s+|\d+\.\s+|>\s*)", stripped):
            _flush_paragraph(para_buf, headings, candidate_facts, order_ref)
        para_buf.append(raw_line)
        i += 1

    _flush_paragraph(para_buf, headings, candidate_facts, order_ref)

    summary = _clean_md_inline(str(fm.get("summary") or fm.get("description") or ""))
    if summary and len(candidate_facts) < 3:
        candidate_facts.append((3.0, 999999, summary[:180]))

    candidate_facts.sort(key=lambda item: (-item[0], item[1]))
    unique_imports: list[str] = []
    for imp in candidate_imports:
        if imp not in unique_imports:
            unique_imports.append(imp)
        if len(unique_imports) >= 3:
            break

    short_id = skill_id.split("/", 1)[-1] if "/" in skill_id else skill_id
    header = f"[{short_id}]"
    compact_api = _compact_imports(unique_imports)
    api_line = f"API: {compact_api}" if compact_api else ""
    ref_line = f"REF: {local_path}" if local_path else ""

    overhead = len(header) + (len(api_line) + 1 if api_line else 0) + (len(ref_line) + 1 if ref_line else 0) + 4
    budget_for_rules = max(max_chars - overhead, 180)

    chosen_rules: list[str] = []
    used = 0
    for sc, _ord, txt in candidate_facts:
        if sc <= 0:
            continue
        snippet = _telegraph_text(txt)
        cap_len = 120 if snippet.startswith(("avoid ", "prefer ")) else 88
        if len(snippet) > cap_len:
            snippet = snippet[: cap_len - 3].rstrip(" ,;:") + "..."
        if _is_redundant(snippet, chosen_rules):
            continue
        add_len = len(snippet) + (2 if chosen_rules else 0)
        if used + add_len > budget_for_rules + 110:
            continue
        chosen_rules.append(snippet)
        used += add_len
        if len(chosen_rules) >= 16:
            break

    grouped = _group_prefixed_rules(chosen_rules)
    packed: list[str] = []
    packed_len = 0
    for item in grouped:
        add_l = len(item) + (2 if packed else 0)
        if packed_len + add_l > budget_for_rules and packed:
            continue
        packed.append(item)
        packed_len += add_l

    parts = [header]
    if packed:
        parts.append("; ".join(packed))
    if api_line:
        parts.append(api_line)
    if ref_line:
        parts.append(ref_line)

    capsule = "\n".join(parts)
    if len(capsule) > max_chars:
        capsule = capsule[: max_chars - 3].rstrip() + "..."

    if cache_file and cache_dir:
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(
                json.dumps(
                    {"hash": raw_hash, "capsule": capsule, "signals": signals},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except OSError as exc:
            _LOG.debug("Skipping capsule cache write %s: %s", cache_file, exc)

    return DistilledCapsule(
        skill_id=skill_id,
        name=name,
        source=source,
        capsule=capsule,
        raw_bytes=raw_bytes,
        capsule_bytes=len(capsule.encode("utf-8")),
        from_cache=False,
        signals=signals,
    )


def should_preserve_full(raw_md: str, skill_dir: Path | None = None) -> tuple[bool, list[str], list[str]]:
    """Return (is_procedural, sibling_scripts, sibling_refs) for adaptive lossless mode."""
    fm, body, _signals = parse_frontmatter(raw_md)
    scripts: list[str] = []
    refs: list[str] = []
    if skill_dir and skill_dir.is_dir():
        s_dir = skill_dir / "scripts"
        if s_dir.is_dir():
            scripts = [str(p.resolve()) for p in sorted(s_dir.iterdir()) if p.is_file()][:8]
        r_dir = skill_dir / "references"
        if r_dir.is_dir():
            refs = [str(p.resolve()) for p in sorted(r_dir.iterdir()) if p.is_file()][:8]

    explicit_full = str(fm.get("preserve_full") or fm.get("full_skill") or "").lower() in {"1", "true", "yes"}
    numbered_steps = len(re.findall(r"(?m)^\s*\d+\.\s+\S", body))
    preserve = explicit_full or bool(scripts) or bool(refs) or numbered_steps >= 3
    return preserve, scripts, refs


def distill_or_adapt(
    skill_id: str,
    name: str,
    source: str,
    raw_md: str,
    *,
    local_path: str | None = None,
    skill_dir: Path | None = None,
    cache_dir: Path | None = None,
    max_chars: int = DEFAULT_MAX_CHARS,
    mode: str = "adaptive",
    full_max_chars: int = 12000,
) -> DistilledCapsule:
    """Return lossless full SKILL.md for procedural/script skills or compact Telegraph capsule."""
    resolved_mode = (mode or "adaptive").strip().lower()
    if resolved_mode not in {"adaptive", "capsule", "full"}:
        resolved_mode = "adaptive"

    preserve, sibling_scripts, sibling_refs = should_preserve_full(raw_md, skill_dir)
    if resolved_mode == "full" or (resolved_mode == "adaptive" and preserve):
        short_id = skill_id.split("/", 1)[-1] if "/" in skill_id else skill_id
        _fm, body, signals = parse_frontmatter(raw_md)
        body_clean = (body or raw_md).strip()
        if len(body_clean) > full_max_chars:
            body_clean = body_clean[:full_max_chars].rstrip() + "\n...[truncated; inspect local SKILL.md]"
        lines = [f"[{short_id} | lossless]", body_clean]
        if local_path:
            lines.append(f"SKILL_PATH: {local_path}")
        if sibling_scripts:
            lines.append("SCRIPTS: " + ", ".join(sibling_scripts))
        if sibling_refs:
            lines.append("REFERENCES: " + ", ".join(sibling_refs))
        full_payload = "\n".join(lines)
        raw_bytes = len(raw_md.encode("utf-8", errors="replace"))
        return DistilledCapsule(
            skill_id=skill_id,
            name=name,
            source=source,
            capsule=full_payload,
            raw_bytes=raw_bytes,
            capsule_bytes=len(full_payload.encode("utf-8")),
            from_cache=False,
            signals=signals,
            mode="full",
            skill_path=local_path,
        )

    cap = distill_skill(
        skill_id,
        name,
        source,
        raw_md,
        local_path=None,
        cache_dir=cache_dir,
        max_chars=max_chars,
    )
    capsule_text = cap.capsule
    if local_path:
        capsule_text = f"{capsule_text}\nFULL_SKILL_PATH: {local_path}"
    return DistilledCapsule(
        skill_id=cap.skill_id,
        name=cap.name,
        source=cap.source,
        capsule=capsule_text,
        raw_bytes=cap.raw_bytes,
        capsule_bytes=len(capsule_text.encode("utf-8")),
        from_cache=cap.from_cache,
        signals=cap.signals,
        mode="capsule",
        skill_path=local_path,
    )
