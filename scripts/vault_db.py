"""SQLite FTS5 + BM25 index and on-demand loader for local and 107k+ catalog skills."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from catalog_url import (
    HERMES_INDEX_URL,
    derive_skill_urls,
    fetch_skill_markdown,
    http_get_bytes,
)
from scanner import ScanOutcome, scan_skill_directory, scan_skill_markdown

DEFAULT_SEARCH_LIMIT = 5
MAX_SEARCH_LIMIT = 15
MAX_SUMMARY_CHARS = 85
MAX_INLINE_BODY_CHARS = 12000
MAX_CATALOG_BYTES = 120 * 1024 * 1024

_FTS_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]+")
_FTS_RESERVED = frozenset({"and", "or", "not", "near"})


@dataclass(frozen=True)
class VaultPaths:
    """Filesystem layout for Skill Vault catalog, SQLite index, and cache."""

    vault_home: Path
    db_path: Path
    catalog_path: Path
    cache_dir: Path
    custom_dir: Path
    gemini_config_dir: Path
    builtin_dir: Path

    @classmethod
    def resolve(
        cls,
        vault_home: Path | None = None,
        *,
        gemini_config_dir: Path | None = None,
        builtin_dir: Path | None = None,
    ) -> VaultPaths:
        """Build resolved VaultPaths from defaults or explicit overrides."""
        cfg = Path(gemini_config_dir or os.environ.get("SKILL_VAULT_CONFIG_DIR") or (Path.home() / ".gemini" / "config")).resolve()
        home = Path(vault_home or os.environ.get("SKILL_VAULT_HOME") or (cfg / "skill-vault")).resolve()
        builtin = Path(builtin_dir or os.environ.get("SKILL_VAULT_BUILTIN_DIR") or (Path.home() / ".gemini" / "antigravity" / "builtin")).resolve()
        return cls(
            vault_home=home,
            db_path=home / "skills_index.db",
            catalog_path=home / "catalog" / "hermes_skills.json",
            cache_dir=home / "cache",
            custom_dir=home / "custom",
            gemini_config_dir=cfg,
            builtin_dir=builtin,
        )


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp_", suffix=path.suffix)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        tmp_path.replace(path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _compact_text(text: str, max_chars: int = MAX_SUMMARY_CHARS) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max_chars - 1].rstrip() + "…"


def parse_skill_frontmatter(path: Path) -> tuple[str, str]:
    """Extract (name, description) from SKILL.md YAML frontmatter without loading huge bodies."""
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            head = handle.read(8192)
    except OSError:
        return path.parent.name, ""

    lines = head.splitlines()
    name = ""
    description = ""
    if lines and lines[0].strip() == "---":
        fm_lines: list[str] = []
        for line in lines[1:]:
            if line.strip() == "---":
                break
            fm_lines.append(line)

        idx = 0
        while idx < len(fm_lines):
            raw = fm_lines[idx]
            stripped = raw.strip()
            if stripped.startswith("name:"):
                name = stripped.partition(":")[2].strip().strip("'\"")
            elif stripped.startswith("description:"):
                val = stripped.partition(":")[2].strip()
                if val in {">", ">-", "|", "|-"}:
                    parts: list[str] = []
                    idx += 1
                    while idx < len(fm_lines) and (fm_lines[idx].startswith(" ") or fm_lines[idx].startswith("\t") or not fm_lines[idx].strip()):
                        if fm_lines[idx].strip():
                            parts.append(fm_lines[idx].strip())
                        idx += 1
                    description = " ".join(parts)
                    continue
                description = val.strip("'\"")
            idx += 1

    if not name:
        name = path.parent.name
    if not description:
        for line in lines:
            s = line.strip()
            if s and s != "---" and not s.startswith("#"):
                description = s
                break
    return name, description


def _discover_local_skill_rows(paths: VaultPaths) -> list[tuple[Any, ...]]:
    """Collect local plugin, builtin, global, and custom SKILL.md metadata rows."""
    roots: list[tuple[str, Path]] = [
        ("local-custom", paths.custom_dir),
        ("local-global", paths.gemini_config_dir / "skills"),
        ("local-plugin", paths.gemini_config_dir / "plugins"),
        ("local-builtin", paths.builtin_dir / "skills"),
        ("local-builtin-plugin", paths.builtin_dir / "plugins"),
    ]
    rows: list[tuple[Any, ...]] = []
    seen_ids: set[str] = set()

    for scope, root in roots:
        if not root.is_dir():
            continue
        for skill_md in sorted(root.rglob("SKILL.md")):
            # Skip test fixtures, vendored upstream mirrors inside plugins, and caches
            parts_low = {p.lower() for p in skill_md.parts}
            if {"tests", "__pycache__", "node_modules", ".git", "upstream"} & parts_low:
                continue
            rel = skill_md.relative_to(root).as_posix()
            parent_dir = skill_md.parent.name
            if scope == "local-plugin":
                plugin_name = skill_md.relative_to(root).parts[0]
                skill_id = f"plugin:{plugin_name}/{parent_dir}"
                category = plugin_name
            elif scope == "local-builtin-plugin":
                plugin_name = skill_md.relative_to(root).parts[0]
                skill_id = f"builtin-plugin:{plugin_name}/{parent_dir}"
                category = plugin_name
            else:
                skill_id = f"{scope}:{parent_dir}"
                category = scope

            if skill_id in seen_ids:
                digest = hashlib.sha1(rel.encode("utf-8")).hexdigest()[:6]
                skill_id = f"{skill_id}#{digest}"
            seen_ids.add(skill_id)

            name, desc = parse_skill_frontmatter(skill_md)
            rows.append(
                (
                    skill_id,
                    name,
                    scope,
                    category,
                    category,
                    desc,
                    1,
                    str(skill_md.resolve()),
                    None,
                    None,
                    rel,
                    1,
                )
            )
    return rows


def _catalog_entry_id(source: str, identifier: str | None, name: str, seen_ids: set[str]) -> str:
    base = identifier.strip() if identifier and "/" in identifier else (
        f"{source.lower()}/{identifier.strip()}" if identifier and identifier.strip() else f"{source.lower()}/{name.strip()}"
    )
    candidate = base
    n = 2
    while candidate in seen_ids:
        candidate = f"{base}#{n}"
        n += 1
    seen_ids.add(candidate)
    return candidate


def _load_catalog_rows(catalog_path: Path) -> list[tuple[Any, ...]]:
    """Parse Hermes JSON catalog into normalized SQLite rows."""
    if not catalog_path.is_file():
        return []
    raw = json.loads(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise TypeError(f"Expected JSON list in {catalog_path}")

    rows: list[tuple[Any, ...]] = []
    seen_ids: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        source = str(item.get("source") or "hermes").strip()
        category = str(item.get("category") or "other").strip()
        tags_raw = item.get("tags") or []
        tags = ", ".join(str(t).strip() for t in tags_raw if str(t).strip()) if isinstance(tags_raw, list) else ""
        desc = str(item.get("description") or "").strip()
        ident_raw = item.get("identifier")
        identifier = str(ident_raw).strip() if isinstance(ident_raw, str) and ident_raw.strip() else None
        inst_ident = str(item.get("installIdentifier") or "").strip() or None
        source_url = str(item.get("sourceUrl") or "").strip() or None

        skill_id = _catalog_entry_id(source, identifier or inst_ident, name, seen_ids)
        primary_url, _ = derive_skill_urls(item)
        fetchable = 1 if primary_url else 0

        rows.append(
            (
                skill_id,
                name,
                source,
                category,
                tags,
                desc,
                0,
                None,
                primary_url,
                source_url,
                inst_ident,
                fetchable,
            )
        )
    return rows


def _init_schema(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS meta (
          key TEXT PRIMARY KEY,
          value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS skills (
          rowid INTEGER PRIMARY KEY,
          id TEXT UNIQUE NOT NULL,
          name TEXT NOT NULL,
          source TEXT NOT NULL,
          category TEXT NOT NULL,
          tags TEXT NOT NULL,
          description TEXT NOT NULL,
          is_local INTEGER NOT NULL DEFAULT 0,
          local_path TEXT,
          download_url TEXT,
          source_url TEXT,
          install_identifier TEXT,
          fetchable INTEGER NOT NULL DEFAULT 1
        );
        CREATE INDEX IF NOT EXISTS idx_skills_name_lower ON skills(lower(name));
        CREATE INDEX IF NOT EXISTS idx_skills_source_lower ON skills(lower(source));
        CREATE INDEX IF NOT EXISTS idx_skills_category_lower ON skills(lower(category));
        CREATE VIRTUAL TABLE IF NOT EXISTS skills_fts USING fts5(
          id,
          name,
          tags,
          category,
          description,
          content='skills',
          content_rowid='rowid',
          tokenize='unicode61 tokenchars ''-_'''
        );
        """
    )


def _tokenize_fts(query: str) -> list[str]:
    tokens: list[str] = []
    for raw in _FTS_TOKEN_RE.findall(query):
        low = raw.lower()
        if low in _FTS_RESERVED or low in tokens:
            continue
        tokens.append(low)
    return tokens[:8]


class SkillVault:
    """High-speed local SQLite FTS5 catalog + security-scanned SKILL.md loader."""

    def __init__(self, paths: VaultPaths | None = None) -> None:
        self.paths = paths or VaultPaths.resolve()
        self.paths.vault_home.mkdir(parents=True, exist_ok=True)
        self.paths.cache_dir.mkdir(parents=True, exist_ok=True)
        self.paths.custom_dir.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.paths.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        return conn

    def rebuild_index(self) -> dict[str, Any]:
        """Rebuild SQLite FTS5 index from local skills and cached Hermes catalog JSON."""
        local_rows = _discover_local_skill_rows(self.paths)
        remote_rows = _load_catalog_rows(self.paths.catalog_path)
        all_rows = local_rows + remote_rows

        conn = self._connect()
        try:
            _init_schema(conn)
            with conn:
                conn.execute("DELETE FROM skills")
                conn.executemany(
                    """
                    INSERT INTO skills (
                      id, name, source, category, tags, description,
                      is_local, local_path, download_url, source_url, install_identifier, fetchable
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    all_rows,
                )
                conn.execute("INSERT INTO skills_fts(skills_fts) VALUES('rebuild')")
                now = datetime.now(timezone.utc).isoformat()
                conn.execute(
                    "INSERT OR REPLACE INTO meta(key, value) VALUES('indexed_utc', ?)",
                    (now,),
                )
        finally:
            conn.close()

        return {
            "status": "INDEXED",
            "local_skills": len(local_rows),
            "catalog_skills": len(remote_rows),
            "total_skills": len(all_rows),
            "db_path": str(self.paths.db_path),
        }

    def ensure_indexed(self) -> None:
        """Build the SQLite index automatically if absent or empty."""
        if not self.paths.db_path.is_file():
            self.rebuild_index()
            return
        conn = self._connect()
        try:
            cnt = conn.execute("SELECT COUNT(*) FROM skills").fetchone()[0]
        except sqlite3.Error:
            cnt = 0
        finally:
            conn.close()
        if cnt == 0:
            self.rebuild_index()

    def search(
        self,
        query: str,
        *,
        source: str | None = None,
        category: str | None = None,
        local_only: bool = False,
        limit: int = DEFAULT_SEARCH_LIMIT,
        page: int = 1,
    ) -> dict[str, Any]:
        """Search skills with weighted BM25 ranking and return compact top-N summaries."""
        self.ensure_indexed()
        eff_limit = max(1, min(int(limit), MAX_SEARCH_LIMIT))
        eff_page = max(1, int(page))
        offset = (eff_page - 1) * eff_limit

        filters: list[str] = []
        filter_params: list[Any] = []
        if local_only:
            filters.append("s.is_local = 1")
        if source and source.strip():
            filters.append("lower(s.source) = lower(?)")
            filter_params.append(source.strip())
        if category and category.strip():
            filters.append("lower(s.category) = lower(?)")
            filter_params.append(category.strip())
        where_extra = (" AND " + " AND ".join(filters)) if filters else ""

        q_clean = query.strip()
        tokens = _tokenize_fts(q_clean)
        conn = self._connect()
        try:
            rows: list[sqlite3.Row] = []
            seen: set[str] = set()

            if tokens:
                and_expr = " AND ".join(f'"{t}"*' for t in tokens)
                rows.extend(self._run_fts_query(conn, and_expr, where_extra, filter_params, eff_limit, offset))
                seen.update(str(r["id"]) for r in rows)

                if len(rows) < eff_limit and len(tokens) > 1 and eff_page == 1:
                    or_expr = " OR ".join(f'"{t}"*' for t in tokens)
                    more = self._run_fts_query(conn, or_expr, where_extra, filter_params, eff_limit * 2, 0)
                    for r in more:
                        rid = str(r["id"])
                        if rid not in seen:
                            rows.append(r)
                            seen.add(rid)
                            if len(rows) >= eff_limit:
                                break
            elif q_clean:
                like_pat = f"%{q_clean}%"
                sql = f"""
                    SELECT s.id, s.name, s.source, s.category, s.description, s.is_local, s.fetchable
                    FROM skills s
                    WHERE (s.name LIKE ? OR s.description LIKE ? OR s.tags LIKE ?){where_extra}
                    ORDER BY s.is_local DESC, s.fetchable DESC, length(s.name) ASC
                    LIMIT ? OFFSET ?
                """
                rows = conn.execute(sql, [like_pat, like_pat, like_pat, *filter_params, eff_limit, offset]).fetchall()
            else:
                sql = f"""
                    SELECT s.id, s.name, s.source, s.category, s.description, s.is_local, s.fetchable
                    FROM skills s
                    WHERE 1=1{where_extra}
                    ORDER BY s.is_local DESC, s.fetchable DESC, s.name ASC
                    LIMIT ? OFFSET ?
                """
                rows = conn.execute(sql, [*filter_params, eff_limit, offset]).fetchall()
        finally:
            conn.close()

        matches: list[dict[str, Any]] = []
        for r in rows[:eff_limit]:
            item: dict[str, Any] = {
                "id": r["id"],
                "name": r["name"],
                "src": r["source"],
                "desc": _compact_text(str(r["description"])),
            }
            if r["is_local"]:
                item["local"] = True
            elif not r["fetchable"]:
                item["portal_only"] = True
            matches.append(item)

        return {
            "count": len(matches),
            "matches": matches,
        }

    def _run_fts_query(
        self,
        conn: sqlite3.Connection,
        fts_expr: str,
        where_extra: str,
        filter_params: list[Any],
        limit: int,
        offset: int,
    ) -> list[sqlite3.Row]:
        sql = f"""
            SELECT s.id, s.name, s.source, s.category, s.description, s.is_local, s.fetchable
            FROM skills_fts
            JOIN skills s ON s.rowid = skills_fts.rowid
            WHERE skills_fts MATCH ?{where_extra}
            ORDER BY (
              bm25(skills_fts, 4.0, 12.0, 5.0, 3.0, 2.0)
              - CASE
                  WHEN s.is_local = 1 THEN 6.0
                  WHEN s.fetchable = 1 THEN 1.5
                  ELSE -5.0
                END
            ) ASC, length(s.name) ASC
            LIMIT ? OFFSET ?
        """
        return conn.execute(sql, [fts_expr, *filter_params, limit, offset]).fetchall()

    def _lookup_row(self, skill_id: str) -> sqlite3.Row | None:
        self.ensure_indexed()
        cleaned = skill_id.strip()
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM skills WHERE id = ?", (cleaned,)).fetchone()
            if row is not None:
                return row
            matches = conn.execute(
                "SELECT * FROM skills WHERE lower(name) = lower(?) ORDER BY is_local DESC, fetchable DESC LIMIT 2",
                (cleaned,),
            ).fetchall()
            if len(matches) == 1:
                return matches[0]
            return None
        finally:
            conn.close()

    def _is_trusted_local_path(self, path: Path) -> bool:
        resolved = path.resolve()
        allowed_roots = (
            self.paths.gemini_config_dir.resolve(),
            self.paths.builtin_dir.resolve(),
            self.paths.custom_dir.resolve(),
        )
        return any(resolved.is_relative_to(root) for root in allowed_roots)

    def load(
        self,
        skill_id: str,
        *,
        include_body: bool = False,
        force_fetch: bool = False,
        fetcher: Any = http_get_bytes,
    ) -> dict[str, Any]:
        """Resolve, verify, and security-scan one skill, returning its local path (and optional body)."""
        row = self._lookup_row(skill_id)
        if row is None:
            return {
                "status": "NOT_FOUND",
                "id": skill_id,
                "hint": "Call search first with concise keywords to find the exact skill id.",
            }

        sid = str(row["id"])
        name = str(row["name"])
        src = str(row["source"])

        if row["is_local"] and row["local_path"]:
            local_path = Path(str(row["local_path"]))
            if not self._is_trusted_local_path(local_path) or not local_path.is_file():
                return {"status": "NOT_FOUND", "id": sid, "error": "Local SKILL.md path missing or untrusted"}
            text = local_path.read_text(encoding="utf-8", errors="replace")
            scan: ScanOutcome = scan_skill_markdown(text, allow_local_trusted=True)
            res: dict[str, Any] = {
                "status": "READY",
                "id": sid,
                "name": name,
                "src": src,
                "path": str(local_path.resolve()),
                "scan": scan.to_dict(),
                "bytes": len(text.encode("utf-8")),
                "next_step": "Delegate reading/running this SKILL.md path to an isolated subagent when heavy.",
            }
            if include_body:
                res["body"] = text[:MAX_INLINE_BODY_CHARS]
            return res

        if not row["fetchable"]:
            return {
                "status": "NO_DIRECT_DOWNLOAD",
                "id": sid,
                "name": name,
                "src": src,
                "source_url": row["source_url"],
                "message": "Portal-only catalog entry without a raw SKILL.md file.",
            }

        cache_key = hashlib.sha256(sid.encode("utf-8")).hexdigest()[:24]
        cached_file = self.paths.cache_dir / cache_key / "SKILL.md"
        resolved_url = row["download_url"]

        if cached_file.is_file() and not force_fetch:
            text = cached_file.read_text(encoding="utf-8", errors="replace")
        else:
            try:
                resolved_url, text = fetch_skill_markdown(
                    primary_url=row["download_url"],
                    source_url=row["source_url"],
                    install_identifier=row["install_identifier"],
                    fetcher=fetcher,
                )
            except (OSError, ValueError, RuntimeError) as exc:
                return {
                    "status": "FETCH_FAILED",
                    "id": sid,
                    "name": name,
                    "src": src,
                    "source_url": row["source_url"],
                    "error": str(exc),
                }

        scan = scan_skill_markdown(text, allow_local_trusted=False)
        if scan.status == "BLOCKED":
            return {
                "status": "SCAN_BLOCKED",
                "id": sid,
                "name": name,
                "src": src,
                "scan": scan.to_dict(),
                "message": "Remote SKILL.md blocked by static supply-chain security scan.",
            }

        if not cached_file.is_file() or force_fetch:
            _atomic_write_bytes(cached_file, text.encode("utf-8"))

        res = {
            "status": "READY",
            "id": sid,
            "name": name,
            "src": src,
            "path": str(cached_file.resolve()),
            "resolved_url": resolved_url,
            "scan": scan.to_dict(),
            "bytes": len(text.encode("utf-8")),
            "next_step": "Read or delegate this cached SKILL.md path via an isolated subagent to keep main chat clean.",
        }
        if include_body:
            res["body"] = text[:MAX_INLINE_BODY_CHARS]
        return res

    def refresh(self, *, fetch_remote: bool = False) -> dict[str, Any]:
        """Re-scan local plugin/builtin skills and optionally conditional-refresh Hermes catalog."""
        remote_status = "local_only"
        if fetch_remote:
            etag_path = self.paths.catalog_path.with_suffix(".etag")
            headers: dict[str, str] = {}
            if self.paths.catalog_path.is_file() and etag_path.is_file():
                headers["If-None-Match"] = etag_path.read_text(encoding="utf-8").strip()
            status, resp_headers, body = http_get_bytes(
                HERMES_INDEX_URL,
                headers=headers,
                max_bytes=MAX_CATALOG_BYTES,
                timeout=45.0,
            )
            if status == 304:
                remote_status = "not_modified_304"
            elif 200 <= status < 300:
                _atomic_write_bytes(self.paths.catalog_path, body)
                if "etag" in resp_headers:
                    _atomic_write_bytes(etag_path, resp_headers["etag"].encode("utf-8"))
                remote_status = "updated"
        summary = self.rebuild_index()
        summary["remote_status"] = remote_status
        return summary


def trust_config_path(paths: VaultPaths) -> Path:
    """Return path to trust policy and approved remote skill IDs."""
    return paths.vault_home / "trust.json"


def load_trust_config(paths: VaultPaths) -> dict[str, Any]:
    """Load trust policy with safe defaults (remote unvetted auto-injection disabled)."""
    cfg: dict[str, Any] = {
        "allow_remote_inject": False,
        "injection_mode": "adaptive",
        "approved_ids": [],
    }
    tpath = trust_config_path(paths)
    if tpath.is_file():
        try:
            loaded = json.loads(tpath.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg["allow_remote_inject"] = bool(loaded.get("allow_remote_inject", False))
                mode = str(loaded.get("injection_mode") or "adaptive").strip().lower()
                if mode in {"adaptive", "capsule", "full"}:
                    cfg["injection_mode"] = mode
                raw_ids = loaded.get("approved_ids") or []
                if isinstance(raw_ids, list):
                    cfg["approved_ids"] = sorted({str(x).strip() for x in raw_ids if str(x).strip()})
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    env_remote = os.environ.get("SKILL_VAULT_REMOTE_INJECT", "").strip().lower()
    if env_remote in {"1", "true", "yes"}:
        cfg["allow_remote_inject"] = True
    elif env_remote in {"0", "false", "no"}:
        cfg["allow_remote_inject"] = False

    env_mode = os.environ.get("SKILL_VAULT_MODE", "").strip().lower()
    if env_mode in {"adaptive", "capsule", "full"}:
        cfg["injection_mode"] = env_mode
    return cfg


def save_trust_config(paths: VaultPaths, data: dict[str, Any]) -> None:
    """Persist trust policy atomically into vault_home/trust.json."""
    clean = {
        "allow_remote_inject": bool(data.get("allow_remote_inject", False)),
        "injection_mode": str(data.get("injection_mode") or "adaptive"),
        "approved_ids": sorted({str(x).strip() for x in (data.get("approved_ids") or []) if str(x).strip()}),
    }
    _atomic_write_bytes(trust_config_path(paths), (json.dumps(clean, indent=2) + "\n").encode("utf-8"))


def approve_skill(
    paths: VaultPaths,
    skill_id: str,
    *,
    fetcher: Any = http_get_bytes,
) -> dict[str, Any]:
    """Fetch, preflight-scan, and explicitly approve one skill for PreInvocation routing."""
    vault = SkillVault(paths=paths)
    loaded = vault.load(skill_id, fetcher=fetcher)
    if loaded.get("status") != "READY":
        return loaded
    cfg = load_trust_config(paths)
    approved = set(cfg.get("approved_ids") or [])
    approved.add(str(loaded["id"]))
    cfg["approved_ids"] = sorted(approved)
    save_trust_config(paths, cfg)
    return {
        "status": "APPROVED",
        "id": loaded["id"],
        "name": loaded.get("name"),
        "scan": loaded.get("scan"),
        "path": loaded.get("path"),
    }


def _safe_skill_slug(raw_name: str, fallback: str = "skill") -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "-", raw_name.lower()).strip("-_")
    return slug[:60] or fallback


def install_skill_native(
    paths: VaultPaths,
    skill_id: str,
    *,
    scope: str = "user",
    cwd: str | None = None,
    fetcher: Any = http_get_bytes,
) -> dict[str, Any]:
    """Download/scan a skill and install it natively into Antigravity's skills folder."""
    vault = SkillVault(paths=paths)
    loaded = vault.load(skill_id, fetcher=fetcher)
    if loaded.get("status") != "READY":
        return loaded

    src_skill_md = Path(str(loaded["path"])).resolve()
    src_dir = src_skill_md.parent
    is_trusted_local = str(loaded.get("src") or "").startswith("local-")

    has_bundle = (src_dir / "scripts").is_dir() or (src_dir / "references").is_dir()
    if has_bundle:
        scan = scan_skill_directory(src_dir, allow_local_trusted=is_trusted_local)
    else:
        scan = scan_skill_markdown(src_skill_md.read_text(encoding="utf-8", errors="replace"), allow_local_trusted=is_trusted_local)

    if scan.status == "BLOCKED":
        return {
            "status": "SCAN_BLOCKED",
            "id": loaded["id"],
            "scan": scan.to_dict(),
            "message": "Blocked by Python AST + static preflight check; native install aborted.",
        }

    slug = _safe_skill_slug(str(loaded.get("name") or loaded["id"]))
    if scope == "project":
        base_root = Path(cwd or ".").resolve() / ".agents" / "skills"
    else:
        base_root = paths.gemini_config_dir.resolve() / "skills"

    base_root.mkdir(parents=True, exist_ok=True)
    target_dir = (base_root / slug).resolve()
    if not target_dir.is_relative_to(base_root.resolve()):
        raise ValueError(f"Unsafe target skill path: {target_dir}")

    target_dir.mkdir(parents=True, exist_ok=True)
    _atomic_write_bytes(target_dir / "SKILL.md", src_skill_md.read_bytes())

    copied_extras: list[str] = []
    for sub_name in ("scripts", "references"):
        sub_src = src_dir / sub_name
        if sub_src.is_dir():
            sub_dst = target_dir / sub_name
            sub_dst.mkdir(parents=True, exist_ok=True)
            for item in sorted(sub_src.iterdir()):
                if item.is_file() and not item.name.startswith("."):
                    _atomic_write_bytes(sub_dst / item.name, item.read_bytes())
                    copied_extras.append(f"{sub_name}/{item.name}")

    cfg = load_trust_config(paths)
    approved = set(cfg.get("approved_ids") or [])
    approved.add(str(loaded["id"]))
    cfg["approved_ids"] = sorted(approved)
    save_trust_config(paths, cfg)
    vault.rebuild_index()

    return {
        "status": "INSTALLED_NATIVE",
        "id": loaded["id"],
        "slug": slug,
        "scope": scope,
        "target_dir": str(target_dir),
        "skill_md": str(target_dir / "SKILL.md"),
        "copied_extras": copied_extras,
        "scan": scan.to_dict(),
    }
