"""Zero-Idle Predictive Signal Indexer & Decomposed Channel Router for ZIPS.

Extracts structural triggers (pathPatterns, importPatterns, promptSignals, tags)
from local skills into SQLite (`skill_triggers`), peeks explicitly mentioned
non-secret workspace files for package imports/filenames, and runs decomposed
domain-channel routing across all 107k+ indexed skills without spending LLM turns.
"""

from __future__ import annotations

import contextlib
import fnmatch
import hashlib
import json
import logging
import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from distiller import DistilledCapsule, distill_skill, parse_frontmatter
from vault_db import SkillVault, VaultPaths, http_get_bytes

_LOG = logging.getLogger(__name__)

_SECRET_FILENAME_RE = re.compile(
    r"(^\.env($|\.)|secret|credential|id_rsa|id_ed25519|\.(pem|key|p12|pfx|keystore)$)",
    re.IGNORECASE,
)
_DIR_TOKEN_RE = re.compile(
    r"(?:^|[\s`\"'(])([A-Za-z]:[\\/][^\s`\"'()<>|;,]+|(?:[A-Za-z0-9_.-]+[\\/])+[A-Za-z0-9_.-]+)"
)
_PATH_TOKEN_RE = re.compile(
    r"(?:^|[\s`\"'(])((?:[A-Za-z]:[\\/])?[A-Za-z0-9_.~\\/-]+\.(?:tsx?|jsx?|py|go|rs|java|kt|rb|yml|yaml|json|toml|sql|sh|tf|cif|pdb|xml)|"
    r"(?:(?:[A-Za-z]:[\\/])?[A-Za-z0-9_.~\\/-]*[/\\])?Dockerfile(?:\.[A-Za-z0-9_-]+)?|package\.json|requirements\.txt|Cargo\.toml|go\.mod|firebase\.json|apphosting\.yaml)",
    re.IGNORECASE,
)
_JS_IMPORT_RE = re.compile(
    r"""(?:from\s+['"]([^'"]+)['"]|require\(\s*['"]([^'"]+)['"]\s*\)|import\(\s*['"]([^'"]+)['"]\s*\))"""
)
_PY_IMPORT_RE = re.compile(r"^(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", re.MULTILINE)
_DOCKER_FROM_RE = re.compile(r"^\s*FROM\s+(\S+)", re.MULTILINE | re.IGNORECASE)

_ACTION_INTENT_RE = re.compile(
    r"\b(inspect|audit|review|check|fix|debug|build|create|setup|set up|configure|"
    r"deploy|migrate|refactor|implement|security|hardening|best[- ]practice|lint|"
    r"optimize|profile|test|analyze|verify|evaluate|validate|scaffold)\b",
    re.IGNORECASE,
)
_STOPWORDS = {
    "the", "and", "for", "with", "this", "that", "from", "into", "your", "have",
    "what", "when", "where", "which", "does", "will", "should", "could", "would",
    "about", "clearly", "report", "findings", "issues", "issue", "files", "file",
    "edit", "not", "only", "using", "use", "used", "how", "why", "can", "explain",
    "mean", "means", "sentence", "please", "help", "code", "project", "check",
    "inspect", "review", "scratch", "security", "correctness", "practice",
    "practices", "best", "yes", "now", "fix", "make", "build", "step", "steps",
    "test", "tests", "testing", "need", "want", "give", "show", "tell", "look",
    "good", "free", "open", "real", "just", "like", "more", "also", "even",
    "well", "everything", "anything", "something", "nothing", "error", "errors",
    "mistake", "mistakes", "result", "results", "diff", "difference", "plugin",
    "plugins", "skill", "skills", "token", "tokens", "account", "accounts",
    "local", "chat", "chats", "system", "thing", "things", "human", "license",
    "copyright", "upload", "push", "pull", "copy", "data", "claim", "claims",
    "proof", "proofs", "case", "study", "work", "write", "plan", "keep", "take",
    "way", "told", "turn", "turns", "understand", "carefully", "believe",
    "basically", "obviously", "otherwise", "whoever", "whatever", "display",
    "visual", "visuals", "website", "github", "repo", "openhuman", "claude",
    "antigravity", "gemini", "swarmui", "stitch", "all", "are", "but", "did",
    "don", "our", "own", "you", "one", "two", "very", "much", "normal",
    "future", "connect", "connected", "switched", "switch", "reducing", "reduce",
    "minimize", "pipeline", "cybersecurity", "documentation", "publish",
    "contributor", "tag", "upgrade", "later", "version", "trending", "loop",
}
_NON_FILE_BRAND_NAMES = {
    "next.js", "nuxt.js", "vue.js", "react.js", "node.js", "svelte.js",
    "express.js", "three.js", "alpine.js", "solid.js", "remix.js",
}
_BUILD_WORDS = ("create", "generate", "scaffold", "new ")
_CREATE_SKILL_SUFFIX_RE = re.compile(r"-(generator|builder|creator|starter|template)\b", re.IGNORECASE)
_FTS_SAFE_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,30}")


@dataclass
class FileSignal:
    display_path: str
    basename: str
    imports: list[str]
    tags: list[str]


@dataclass
class RoutedSkill:
    skill_id: str
    score: float
    channel: str
    capsule: DistilledCapsule


def fast_http_get_bytes(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    max_bytes: int = 512 * 1024,
    timeout: float = 2.5,
) -> tuple[int, dict[str, str], bytes]:
    return http_get_bytes(url, headers=headers, max_bytes=max_bytes, timeout=min(timeout, 2.5))


def _compute_plugins_stamp(paths: VaultPaths) -> str:
    """Fast directory mtime signature across local plugin & builtin skill dirs (<0.5 ms)."""
    entries: list[str] = []
    for base in (paths.gemini_config_dir / "plugins", paths.builtin_dir / "skills"):
        if base.exists():
            try:
                for ent in os.scandir(base):
                    if ent.is_dir():
                        entries.append(f"{base.name}/{ent.name}:{ent.stat().st_mtime_ns}")
            except OSError:
                pass
    entries.sort()
    return hashlib.sha256("|".join(entries).encode("utf-8")).hexdigest()[:24]


def _sync_local_plugins_if_changed(paths: VaultPaths) -> None:
    """Automatically index newly installed or updated plugins on the next prompt."""
    stamp_file = paths.vault_home / "plugins_stamp.json"
    cur_stamp = _compute_plugins_stamp(paths)
    prev_stamp = ""
    if stamp_file.exists():
        try:
            prev_stamp = str(json.loads(stamp_file.read_text(encoding="utf-8")).get("stamp") or "")
        except (OSError, json.JSONDecodeError, ValueError):
            prev_stamp = ""
    if prev_stamp == cur_stamp:
        return

    if prev_stamp:
        # Plugin directory changed after initial setup: refresh local skill entries automatically
        try:
            SkillVault(paths=paths).refresh(fetch_remote=False)
            with contextlib.closing(sqlite3.connect(str(paths.db_path))) as conn, conn:
                conn.execute("DROP TABLE IF EXISTS skill_triggers")
        except (OSError, sqlite3.Error) as exc:
            _LOG.debug("Auto plugin sync skipped: %s", exc)

    try:
        stamp_file.parent.mkdir(parents=True, exist_ok=True)
        stamp_file.write_text(json.dumps({"stamp": cur_stamp}), encoding="utf-8")
    except OSError as exc:
        _LOG.debug("Failed saving plugins stamp: %s", exc)


def ensure_trigger_index(db_path: Path) -> None:
    """Populate or refresh `skill_triggers` from local SKILL.md frontmatter when stale."""
    if not db_path.exists():
        return
    with contextlib.closing(sqlite3.connect(str(db_path))) as conn, conn:
        has_skills = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='skills'"
        ).fetchone()
        if not has_skills:
            return
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_skills_local ON skills(id) WHERE is_local = 1"
        )
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='skill_triggers'"
        ).fetchone()
        if has_tbl:
            expected_cnt = conn.execute(
                "SELECT COUNT(*) FROM skills WHERE is_local = 1"
            ).fetchone()[0]
            existing_cnt = conn.execute("SELECT COUNT(*) FROM skill_triggers").fetchone()[0]
            if existing_cnt == expected_cnt and existing_cnt > 0:
                return

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS skill_triggers (
                skill_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                source TEXT NOT NULL,
                description TEXT NOT NULL,
                local_path TEXT NOT NULL,
                path_patterns TEXT NOT NULL,
                import_patterns TEXT NOT NULL,
                phrases TEXT NOT NULL,
                all_of TEXT NOT NULL,
                any_of TEXT NOT NULL,
                none_of TEXT NOT NULL,
                tags TEXT NOT NULL
            )
            """
        )
        local_rows = conn.execute(
            "SELECT id, name, source, description, local_path FROM skills WHERE is_local = 1 AND local_path IS NOT NULL"
        ).fetchall()

        conn.execute("DELETE FROM skill_triggers")
        inserts: list[tuple[Any, ...]] = []
        for sid, name, source, desc, lpath in local_rows:
            p = Path(lpath)
            if not p.exists():
                continue
            try:
                raw_head = p.read_text(encoding="utf-8", errors="replace")[:8192]
            except OSError as exc:
                _LOG.debug("Failed reading skill frontmatter %s: %s", p, exc)
                continue
            _fm, _body, sig = parse_frontmatter(raw_head)
            inserts.append(
                (
                    sid,
                    name,
                    source,
                    desc or "",
                    str(p),
                    json.dumps(sig.get("path_patterns", []), ensure_ascii=False),
                    json.dumps(sig.get("import_patterns", []), ensure_ascii=False),
                    json.dumps(sig.get("phrases", []), ensure_ascii=False),
                    json.dumps(sig.get("all_of", []), ensure_ascii=False),
                    json.dumps(sig.get("any_of", []), ensure_ascii=False),
                    json.dumps(sig.get("none_of", []), ensure_ascii=False),
                    json.dumps(sig.get("tags", []), ensure_ascii=False),
                )
            )
        conn.executemany(
            """
            INSERT INTO skill_triggers (
                skill_id, name, source, description, local_path,
                path_patterns, import_patterns, phrases, all_of, any_of, none_of, tags
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            inserts,
        )
        conn.commit()


def _load_blocklist(path: Path) -> set[str]:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return set(data.keys())
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            _LOG.debug("Failed reading blocklist %s: %s", path, exc)
    return set()


def _record_blocked(path: Path, skill_id: str, findings: list[str]) -> None:
    data: dict[str, Any] = {}
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            _LOG.debug("Failed loading existing blocklist %s: %s", path, exc)
    data[skill_id] = findings
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        _LOG.debug("Failed saving blocklist %s: %s", path, exc)


def inspect_mentioned_files(
    prompt: str,
    cwd: str | None,
    workspace_paths: list[str] | None,
    *,
    max_files: int = 6,
    max_bytes_per_file: int = 2048,
) -> list[FileSignal]:
    """Extract filenames and package/import tokens from files/dirs named in prompt (never raw contents)."""
    base_roots: list[Path] = []
    for candidate in [cwd, *(workspace_paths or [])]:
        if candidate:
            p = Path(candidate)
            if p.exists() and p not in base_roots:
                base_roots.append(p)

    # First detect any explicitly mentioned directories in the prompt so bare filenames resolve inside them
    mentioned_dirs: list[Path] = []
    for dm in _DIR_TOKEN_RE.finditer(prompt):
        dtok = dm.group(1).strip("`'\",.:;)")
        dp = Path(dtok)
        if dp.is_absolute() and dp.is_dir():
            if dp not in mentioned_dirs:
                mentioned_dirs.append(dp)
        else:
            for r in base_roots:
                cand_d = r / dtok
                if cand_d.is_dir() and cand_d not in mentioned_dirs:
                    mentioned_dirs.append(cand_d)

    roots: list[Path] = mentioned_dirs + [r for r in base_roots if r not in mentioned_dirs]

    raw_candidates = [m.group(1).strip("`'\",.:;)") for m in _PATH_TOKEN_RE.finditer(prompt)]
    seen_paths: set[Path] = set()
    signals: list[FileSignal] = []

    for tok in raw_candidates:
        if len(signals) >= max_files:
            break
        resolved: Path | None = None
        tp = Path(tok)
        if tp.is_absolute() and tp.is_file():
            resolved = tp
        else:
            for r in roots:
                cand = r / tok
                if cand.is_file():
                    resolved = cand
                    break
        if resolved is None:
            base = Path(tok).name
            if (
                base.lower() not in _NON_FILE_BRAND_NAMES or "/" in tok or "\\" in tok
            ) and not _SECRET_FILENAME_RE.search(base):
                signals.append(
                    FileSignal(
                        display_path=tok.replace("\\", "/"),
                        basename=base,
                        imports=[],
                        tags=_infer_file_tags(base, ""),
                    )
                )
            continue

        resolved = resolved.resolve()
        if resolved in seen_paths or _SECRET_FILENAME_RE.search(resolved.name):
            continue
        seen_paths.add(resolved)

        try:
            snippet = resolved.read_bytes()[:max_bytes_per_file].decode("utf-8", errors="replace")
        except OSError as exc:
            _LOG.debug("Failed reading mentioned file %s: %s", resolved, exc)
            snippet = ""

        imports: list[str] = []
        for jm in _JS_IMPORT_RE.finditer(snippet):
            pkg = jm.group(1) or jm.group(2) or jm.group(3)
            if pkg and not pkg.startswith(".") and pkg not in imports:
                imports.append(pkg)
        for pm in _PY_IMPORT_RE.finditer(snippet):
            pkg = (pm.group(1) or pm.group(2) or "").split(".")[0]
            if pkg and pkg not in imports:
                imports.append(pkg)

        tags = _infer_file_tags(resolved.name, snippet)
        signals.append(
            FileSignal(
                display_path=tok.replace("\\", "/"),
                basename=resolved.name,
                imports=imports,
                tags=tags,
            )
        )
    return signals


def _infer_file_tags(basename: str, snippet: str) -> list[str]:
    low = basename.lower()
    tags: list[str] = []
    if low == "dockerfile" or low.startswith("dockerfile.") or low.endswith(".dockerfile"):
        tags.extend(["dockerfile", "docker"])
        if _DOCKER_FROM_RE.search(snippet):
            tags.append("container")
    elif low.endswith((".ts", ".tsx")):
        tags.append("typescript")
    elif low.endswith(".py"):
        tags.append("python")
    elif low in ("firebase.json", "firestore.rules", "apphosting.yaml"):
        tags.append("firebase")
    return tags


def _match_import_pattern(imp: str, pattern: str) -> float:
    imp_l = imp.lower().strip()
    pat_l = pattern.lower().strip()
    if not imp_l or not pat_l:
        return 0.0
    if imp_l == pat_l:
        return 12.0
    if "*" in pat_l and fnmatch.fnmatch(imp_l, pat_l):
        return 10.5
    if imp_l.startswith(pat_l + "/"):
        return 11.0
    if "/" in pat_l and imp_l.endswith("/" + pat_l):
        return 10.0
    return 0.0


def _match_path_pattern(file_sig: FileSignal, pattern: str) -> float:
    p_l = file_sig.display_path.lower().replace("\\", "/")
    b_l = file_sig.basename.lower()
    pat_l = pattern.lower().strip().replace("\\", "/")
    if not pat_l:
        return 0.0
    if b_l == pat_l or p_l.endswith("/" + pat_l) or p_l == pat_l:
        return 7.5
    if fnmatch.fnmatch(p_l, pat_l) or fnmatch.fnmatch(b_l, pat_l):
        return 6.0
    return 0.0


def _score_local_triggers(
    conn: sqlite3.Connection,
    prompt_lower: str,
    file_sigs: list[FileSignal],
) -> dict[str, tuple[float, str, dict[str, Any]]]:
    """Score local skills in `skill_triggers` against file paths, package imports, and prompt signals."""
    rows = conn.execute(
        """
        SELECT skill_id, name, source, description, local_path,
               path_patterns, import_patterns, phrases, all_of, any_of, none_of
        FROM skill_triggers
        """
    ).fetchall()

    results: dict[str, tuple[float, str, dict[str, Any]]] = {}
    prompt_words = set(_FTS_SAFE_RE.findall(prompt_lower))
    has_action = bool(_ACTION_INTENT_RE.search(prompt_lower))

    for row in rows:
        sid, name, src, desc, lpath, pp_j, ip_j, ph_j, all_j, any_j, none_j = row
        if len(pp_j) <= 2 and len(ip_j) <= 2 and len(ph_j) <= 2 and len(all_j) <= 2:
            continue

        none_of = json.loads(none_j)
        if any(neg and neg in prompt_lower for neg in none_of):
            continue

        path_patterns = json.loads(pp_j)
        import_patterns = json.loads(ip_j)
        phrases = json.loads(ph_j)
        all_of = json.loads(all_j)
        any_of = json.loads(any_j)

        best_channel = "prompt"
        best_file_score = 0.0
        for fs in file_sigs:
            f_score = 0.0
            for pat in path_patterns:
                f_score = max(f_score, _match_path_pattern(fs, pat))
            imp_score = 0.0
            for imp in fs.imports:
                for ipat in import_patterns:
                    imp_score = max(imp_score, _match_import_pattern(imp, ipat))
            combined = f_score + imp_score
            if combined > best_file_score:
                best_file_score = combined
                best_channel = f"file:{fs.basename}"

        prompt_sig_score = 0.0
        for ph in phrases:
            ph_l = ph.lower()
            if (
                len(ph_l) >= 5
                and ph_l in prompt_lower
                and re.search(rf"(?<![a-z0-9-]){re.escape(ph_l)}(?![a-z0-9-])", prompt_lower)
            ):
                prompt_sig_score += 8.0
        for grp in all_of:
            if grp and all(w in prompt_words or w in prompt_lower for w in grp):
                prompt_sig_score += 7.5
        if any_of and has_action:
            hits = sum(1 for w in any_of if w in prompt_words)
            if hits >= 2:
                prompt_sig_score += 4.5

        total = best_file_score + prompt_sig_score
        if total >= 7.5:
            results[sid] = (
                total,
                best_channel,
                {"skill_id": sid, "name": name, "source": src, "local_path": lpath, "desc": desc},
            )
    return results


def _is_script_compatible(prompt: str, name: str, desc: str) -> bool:
    """Reject predominantly non-ASCII skills (e.g. CJK) when user prompt is ASCII/Latin."""
    p_clean = [c for c in prompt if c.isalpha()]
    if not p_clean:
        return True
    p_ascii_ratio = sum(1 for c in p_clean if ord(c) < 128) / len(p_clean)
    if p_ascii_ratio < 0.85:
        return True
    sample = f"{name} {desc}"
    s_alpha = [c for c in sample if c.isalpha()]
    if not s_alpha:
        return True
    s_non_ascii_ratio = sum(1 for c in s_alpha if ord(c) >= 128) / len(s_alpha)
    return s_non_ascii_ratio <= 0.15


def _search_fts_channel(
    conn: sqlite3.Connection,
    anchor: str,
    intent_terms: list[str],
    prompt_lower: str,
    *,
    limit: int = 8,
    require_and: bool = False,
) -> list[tuple[float, str]]:
    """Query all 107k skills using column-weighted FTS5 BM25 (id, name, tags > category, desc)."""
    anchor_toks = _FTS_SAFE_RE.findall(anchor.lower())
    if not anchor_toks:
        return []
    anchor_tok = anchor_toks[0]

    clean_intents: list[str] = []
    for t in intent_terms:
        for tok in _FTS_SAFE_RE.findall(t.lower()):
            if tok != anchor_tok and tok not in clean_intents and tok not in _STOPWORDS:
                clean_intents.append(tok)

    queries: list[str] = []
    if clean_intents:
        or_clause = " OR ".join(f'"{t}"' for t in clean_intents[:4])
        queries.append(f'"{anchor_tok}" AND ({or_clause})')
    if not require_and:
        queries.append(f'"{anchor_tok}"')
    if not queries:
        return []

    scored: dict[str, float] = {}
    has_audit_intent = any(
        w in prompt_lower for w in ("audit", "security", "hardening", "check", "lint", "inspect", "review")
    )
    has_build_intent = any(w in prompt_lower for w in _BUILD_WORDS)

    for q_idx, match_expr in enumerate(queries):
        try:
            rows = conn.execute(
                """
                SELECT s.id, s.name, s.source, s.tags, s.description, s.fetchable, s.is_local,
                       bm25(skills_fts, 8.0, 12.0, 4.0, 1.5, 0.5) AS rank
                FROM skills_fts
                JOIN skills s ON s.rowid = skills_fts.rowid
                WHERE skills_fts MATCH ?
                ORDER BY rank
                LIMIT ?
                """,
                (match_expr, limit * 4),
            ).fetchall()
        except sqlite3.OperationalError:
            continue

        for sid, name, src, tags, desc, fetchable, is_local, rank in rows:
            if not fetchable and not is_local:
                continue
            if not _is_script_compatible(prompt_lower, name or "", desc or ""):
                continue
            sc = max(0.5, -float(rank)) + (5.0 if q_idx == 0 and clean_intents else 0.0)
            id_name = f"{sid} {name}".lower()
            id_name_tags = f"{id_name} {tags or ''}".lower()

            if anchor_tok in id_name:
                sc += 10.0
            intent_name_hits = sum(1 for t in clean_intents if t in id_name_tags) if clean_intents else 0
            if clean_intents:
                sc += intent_name_hits * 7.0
            # Pure-prompt fallback must have >= 2 distinct terms anchored in title/id/tags
            if require_and and (anchor_tok not in id_name_tags or intent_name_hits < 1):
                continue
            if has_audit_intent and any(w in id_name for w in ("audit", "hardening", "security", "lint", "reviewer")):
                sc += 10.0
            if has_audit_intent and not has_build_intent and _CREATE_SKILL_SUFFIX_RE.search(sid):
                sc -= 15.0
            if len(desc or "") >= 120:
                sc += 2.0
            elif len(desc or "") < 40:
                sc -= 3.0
            if sc > scored.get(sid, 0.0):
                scored[sid] = sc

    ranked = sorted(((sc, sid) for sid, sc in scored.items()), reverse=True)
    return ranked[:limit]


def route_and_distill(
    prompt: str,
    *,
    cwd: str | None = None,
    workspace_paths: list[str] | None = None,
    exclude_ids: set[str] | None = None,
    vault_paths: VaultPaths | None = None,
    max_skills: int = 2,
) -> list[RoutedSkill]:
    """Deterministic multi-channel router + security scanner + structural distiller."""
    stripped = (prompt or "").strip()
    if not stripped or len(stripped) < 4:
        return []

    excluded = exclude_ids or set()
    prompt_lower = stripped.lower()
    file_sigs = inspect_mentioned_files(stripped, cwd, workspace_paths)
    has_action = bool(_ACTION_INTENT_RE.search(stripped))

    # Zero-idle gate: skip conversational/factual prompts with no file context and no workflow intent
    if not file_sigs and not has_action and len(stripped.split()) < 16:
        return []

    paths = vault_paths or VaultPaths.resolve()
    _sync_local_plugins_if_changed(paths)
    ensure_trigger_index(paths.db_path)
    vault = SkillVault(paths=paths)
    capsule_cache_dir = paths.vault_home / "distilled"
    blocklist_path = paths.vault_home / "scan_blocklist.json"
    blocked_ids = _load_blocklist(blocklist_path)

    # Ordered list of channels, each holding ranked fallback candidates [(score, sid), ...]
    channels: list[tuple[str, list[tuple[float, str]]]] = []
    covered_channels: set[str] = set()

    with contextlib.closing(sqlite3.connect(str(paths.db_path))) as conn, conn:
        local_hits = _score_local_triggers(conn, prompt_lower, file_sigs)
        audit_words = []
        if any(w in prompt_lower for w in ("audit", "security", "hardening", "lint", "inspect", "review", "check")):
            audit_words = ["audit", "security", "hardening", "lint", "reviewer"]

        for fs in file_sigs:
            ch_name = f"file:{fs.basename}"
            local_cands = sorted(
                ((sc, sid) for sid, (sc, ch, _meta) in local_hits.items() if ch == ch_name and sid not in excluded and sid not in blocked_ids),
                reverse=True,
            )
            if local_cands and local_cands[0][0] >= 7.5:
                channels.append((ch_name, local_cands[:3]))
                covered_channels.add(ch_name)
                continue

            anchor = fs.tags[0] if fs.tags else fs.basename
            intents = audit_words + fs.imports[:2] + [t for t in fs.tags[1:] if t != anchor]
            fts_hits = _search_fts_channel(conn, anchor, intents, prompt_lower, limit=6)
            valid_fts = [(sc, sid) for sc, sid in fts_hits if sid not in excluded and sid not in blocked_ids and sc >= 14.0]
            if valid_fts:
                channels.append((ch_name, valid_fts[:4]))
                covered_channels.add(ch_name)

        # Prompt-only local triggers not covered by files
        prompt_local = sorted(
            ((sc, ch, sid) for sid, (sc, ch, _meta) in local_hits.items() if sid not in excluded and sid not in blocked_ids and ch not in covered_channels and sc >= 11.5),
            reverse=True,
        )
        for sc, ch, sid in prompt_local:
            channels.append((ch, [(sc, sid)]))
            covered_channels.add(ch)
            break

        # Pure prompt-based workflow fallback (only for focused domain queries, never long conversational rants)
        if not channels and has_action and len(stripped.split()) <= 28:
            prompt_terms = [
                t for t in _FTS_SAFE_RE.findall(prompt_lower) if t not in _STOPWORDS and len(t) >= 4
            ]
            if len(prompt_terms) >= 2:
                fts_hits = _search_fts_channel(
                    conn, prompt_terms[0], prompt_terms[1:4], prompt_lower, limit=5, require_and=True
                )
                valid_fts = [(sc, sid) for sc, sid in fts_hits if sid not in excluded and sid not in blocked_ids and sc >= 24.0]
                if valid_fts:
                    channels.append(("prompt-fts", valid_fts[:3]))

    # Sort channels by their top candidate's priority score descending
    channels.sort(key=lambda ch_pair: -(ch_pair[1][0][0] if ch_pair[1] else 0.0))

    chosen_ids: set[str] = set()
    final_results: list[RoutedSkill] = []

    for ch_name, cands in channels:
        if len(final_results) >= max_skills:
            break
        for sc, sid in cands:
            if sid in chosen_ids or sid in excluded or sid in blocked_ids:
                continue
            loaded = vault.load(sid, fetcher=fast_http_get_bytes)
            scan = loaded.get("scan") or {}
            if loaded.get("status") != "READY" or scan.get("status") in ("BLOCK", "BLOCKED"):
                if scan.get("status") in ("BLOCK", "BLOCKED"):
                    _record_blocked(blocklist_path, sid, list(scan.get("findings") or []))
                    blocked_ids.add(sid)
                continue
            lpath = loaded.get("path")
            if not lpath or not Path(lpath).exists():
                continue
            raw_md = Path(lpath).read_text(encoding="utf-8", errors="replace")
            cap = distill_skill(
                sid,
                loaded.get("name", sid),
                loaded.get("src", "unknown"),
                raw_md,
                local_path=None,
                cache_dir=capsule_cache_dir,
            )
            chosen_ids.add(sid)
            final_results.append(RoutedSkill(skill_id=sid, score=sc, channel=ch_name, capsule=cap))
            break  # One winning validated capsule per channel

    return final_results
