"""Read-only JSON bridge for the Skill Vault SwarmUI-style Sidecar Display."""

from __future__ import annotations

import argparse
import contextlib
import json
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from distiller import distill_or_adapt
from scanner import scan_skill_markdown
from trigger_index import (
    ensure_trigger_index,
    inspect_mentioned_files,
    route_and_distill,
    suggest_unapproved_remote,
)
from vault_db import SkillVault, VaultPaths, load_trust_config
from vault_offload import audit_plugins


def _read_telemetry(tpath: Path, limit: int = 80) -> dict[str, Any]:
    if not tpath.exists():
        return {"events": [], "idle_count": 0, "routed_count": 0, "avg_latency_ms": 0.0, "bytes_saved": 0}
    events: list[dict[str, Any]] = []
    for raw in tpath.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]:
        if raw.strip():
            try:
                events.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
    idle_c = sum(1 for e in events if e.get("mode") == "idle")
    routed_c = sum(1 for e in events if e.get("mode") == "routed")
    lat = [float(e.get("latency_ms", 0.0)) for e in events if "latency_ms" in e]
    saved = sum(max(0, int(e.get("raw_bytes", 0)) - int(e.get("capsule_bytes", 0))) for e in events)
    return {
        "events": list(reversed(events[-25:])),
        "idle_count": idle_c,
        "routed_count": routed_c,
        "avg_latency_ms": round(sum(lat) / len(lat), 1) if lat else 0.0,
        "bytes_saved": saved,
    }


def cmd_summary(paths: VaultPaths) -> dict[str, Any]:
    sources: list[dict[str, Any]] = []
    total = 0
    local_count = 0
    fetchable_count = 0
    trigger_count = 0
    if paths.db_path.exists():
        ensure_trigger_index(paths.db_path)
        with contextlib.closing(sqlite3.connect(str(paths.db_path))) as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM skills").fetchone()[0])
            local_count = int(conn.execute("SELECT COUNT(*) FROM skills WHERE is_local = 1").fetchone()[0])
            fetchable_count = int(
                conn.execute("SELECT COUNT(*) FROM skills WHERE is_local = 1 OR fetchable = 1").fetchone()[0]
            )
            has_trig = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='skill_triggers'").fetchone()
            if has_trig:
                trigger_count = int(conn.execute("SELECT COUNT(*) FROM skill_triggers").fetchone()[0])
            sources = [
                {"source": src, "count": int(cnt)}
                for src, cnt in conn.execute("SELECT source, COUNT(*) FROM skills GROUP BY source ORDER BY COUNT(*) DESC").fetchall()
            ]

    dist_dir = paths.vault_home / "distilled"
    dist_count = len(list(dist_dir.glob("*.json"))) if dist_dir.exists() else 0
    blk_path = paths.vault_home / "scan_blocklist.json"
    blocked_count = 0
    if blk_path.exists():
        try:
            blocked_count = len(json.loads(blk_path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            blocked_count = 0

    trust_cfg = load_trust_config(paths)
    plugins = audit_plugins(paths.gemini_config_dir)
    telem = _read_telemetry(paths.vault_home / "telemetry.jsonl")
    return {
        "total_skills": total,
        "local_skills": local_count,
        "fetchable_skills": fetchable_count,
        "approved_remote_skills": len(trust_cfg.get("approved_ids") or []),
        "allow_remote_inject": bool(trust_cfg.get("allow_remote_inject", False)),
        "injection_mode": str(trust_cfg.get("injection_mode") or "adaptive"),
        "indexed_triggers": trigger_count,
        "distilled_capsules": dist_count,
        "blocked_skills": blocked_count,
        "sources": sources,
        "telemetry": telem,
        "plugins": plugins,
    }


def cmd_search(paths: VaultPaths, query: str, source: str | None, limit: int, offset: int) -> dict[str, Any]:
    if not paths.db_path.exists():
        return {"total": 0, "items": []}
    lim = max(1, min(limit, 100))
    off = max(0, offset)
    q = (query or "").strip()
    local_only = source == "__local__"
    real_source = None if local_only else (source or None)

    with contextlib.closing(sqlite3.connect(str(paths.db_path))) as conn:
        if not q:
            if local_only:
                where_sql = "WHERE is_local = 1"
                params: tuple[Any, ...] = ()
            elif real_source:
                where_sql = "WHERE source = ?"
                params = (real_source,)
            else:
                where_sql = ""
                params = ()

            rows = conn.execute(
                f"SELECT id, name, source, category, tags, description, is_local, local_path, fetchable "
                f"FROM skills {where_sql} ORDER BY is_local DESC, id LIMIT ? OFFSET ?",
                (*params, lim, off),
            ).fetchall()
            cnt = int(conn.execute(f"SELECT COUNT(*) FROM skills {where_sql}", params).fetchone()[0])
        else:
            vault = SkillVault(paths=paths)
            # Fetch deeper window when paginating or local filtering so offset works seamlessly
            fetch_lim = min(100, off + lim)
            res = vault.search(q, source=real_source, limit=fetch_lim)
            raw_matches = res.get("matches", [])
            if local_only:
                raw_matches = [m for m in raw_matches if m.get("local")]
            paged = raw_matches[off : off + lim]
            items = [
                {
                    "id": m["id"],
                    "name": m["name"],
                    "source": m["src"],
                    "category": "",
                    "description": m["desc"],
                    "is_local": bool(m.get("local")),
                    "fetchable": not bool(m.get("portal_only")),
                }
                for m in paged
            ]
            return {"total": len(raw_matches) if local_only else res.get("count", len(raw_matches)), "items": items}

    items = [
        {
            "id": sid,
            "name": nm,
            "source": src,
            "category": cat,
            "description": desc,
            "is_local": bool(is_loc),
            "fetchable": bool(fetchable),
        }
        for sid, nm, src, cat, _tags, desc, is_loc, _lpath, fetchable in rows
    ]
    return {"total": cnt, "items": items}


def cmd_inspect(paths: VaultPaths, skill_id: str, fetch: bool) -> dict[str, Any]:
    vault = SkillVault(paths=paths)
    with contextlib.closing(sqlite3.connect(str(paths.db_path))) as conn:
        row = conn.execute(
            "SELECT id, name, source, category, description, is_local, local_path, download_url, fetchable FROM skills WHERE id = ?",
            (skill_id,),
        ).fetchone()
    if not row:
        return {"error": f"Skill not found: {skill_id}"}

    sid, nm, src, cat, desc, is_loc, lpath, _durl, fetchable = row
    raw_text = ""
    scan_res: dict[str, Any] = {"status": "NOT_FETCHED", "findings": []}
    resolved_path: Path | None = Path(lpath) if lpath and Path(lpath).exists() else None

    if resolved_path is None and fetch and fetchable:
        loaded = vault.load(sid)
        scan_res = loaded.get("scan") or scan_res
        if loaded.get("path") and Path(loaded["path"]).exists():
            resolved_path = Path(loaded["path"])

    if resolved_path is not None and resolved_path.exists():
        raw_text = resolved_path.read_text(encoding="utf-8", errors="replace")
        scan_res = scan_skill_markdown(raw_text, allow_local_trusted=bool(is_loc)).to_dict()
        cap = distill_or_adapt(
            sid,
            nm,
            src,
            raw_text,
            local_path=str(resolved_path.resolve()),
            skill_dir=resolved_path.parent,
            cache_dir=paths.vault_home / "distilled",
            mode="capsule",
        )
        adapt_cap = distill_or_adapt(
            sid,
            nm,
            src,
            raw_text,
            local_path=str(resolved_path.resolve()),
            skill_dir=resolved_path.parent,
            cache_dir=paths.vault_home / "distilled",
            mode="adaptive",
        )
        capsule_text = cap.capsule
        raw_bytes = cap.raw_bytes
        cap_bytes = cap.capsule_bytes
        signals = cap.signals
        default_injection_mode = adapt_cap.mode
    else:
        raw_text = (
            f"# {nm}\n\n{desc or 'Remote skill metadata.'}\n\n"
            + (
                "(Direct SKILL.md available — click Load & Scan Guide to inspect before trusting.)"
                if fetchable
                else "(Portal / metadata entry only — no direct raw SKILL.md download URL.)"
            )
        )
        cap = distill_or_adapt(sid, nm, src, raw_text, local_path=None, mode="capsule")
        capsule_text = cap.capsule
        raw_bytes = len(raw_text.encode("utf-8"))
        cap_bytes = cap.capsule_bytes
        signals = cap.signals
        default_injection_mode = "unavailable" if not fetchable else "capsule"

    return {
        "id": sid,
        "name": nm,
        "source": src,
        "category": cat,
        "description": desc,
        "is_local": bool(is_loc),
        "fetchable": bool(fetchable),
        "cached_on_disk": resolved_path is not None,
        "scan": scan_res,
        "raw_bytes": raw_bytes,
        "capsule_bytes": cap_bytes,
        "compression_ratio": round(raw_bytes / max(cap_bytes, 1), 2),
        "default_injection_mode": default_injection_mode,
        "capsule": capsule_text,
        "raw_preview": raw_text[:12000],
        "signals": signals,
    }


def cmd_simulate(paths: VaultPaths, prompt: str, cwd: str) -> dict[str, Any]:
    t0 = time.perf_counter()
    clean_p = (prompt or "").strip()[:2000]
    fsigs = inspect_mentioned_files(clean_p, cwd, [cwd])
    hits = route_and_distill(clean_p, cwd=cwd, workspace_paths=[cwd], vault_paths=paths, max_skills=2)
    suggestions = [] if hits else suggest_unapproved_remote(clean_p, cwd=cwd, workspace_paths=[cwd], vault_paths=paths)
    dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "latency_ms": dt_ms,
        "mode": "routed" if hits else "idle",
        "added_idle_tokens_if_unmatched": 0,
        "file_signals": [{"basename": f.basename, "imports": f.imports, "tags": f.tags} for f in fsigs],
        "matched": [
            {
                "skill_id": h.skill_id,
                "score": round(h.score, 2),
                "channel": h.channel,
                "injection_mode": h.capsule.mode,
                "raw_bytes": h.capsule.raw_bytes,
                "capsule_bytes": h.capsule.capsule_bytes,
                "capsule": h.capsule.capsule,
            }
            for h in hits
        ],
        "discoverable_unapproved_remote": suggestions,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Skill Vault Sidecar JSON Bridge")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("summary")
    p_s = sub.add_parser("search")
    p_s.add_argument("--q", default="")
    p_s.add_argument("--source", default="")
    p_s.add_argument("--limit", type=int, default=40)
    p_s.add_argument("--offset", type=int, default=0)

    p_i = sub.add_parser("inspect")
    p_i.add_argument("--id", required=True)
    p_i.add_argument("--fetch", action="store_true")

    p_sim = sub.add_parser("simulate")
    p_sim.add_argument("--prompt", required=True)
    p_sim.add_argument("--cwd", default=str(_REPO_ROOT))

    args = parser.parse_args(argv)
    paths = VaultPaths.resolve()
    if args.action == "summary":
        out = cmd_summary(paths)
    elif args.action == "search":
        out = cmd_search(paths, args.q, args.source or None, args.limit, args.offset)
    elif args.action == "inspect":
        out = cmd_inspect(paths, args.id, args.fetch)
    elif args.action == "simulate":
        out = cmd_simulate(paths, args.prompt, args.cwd)
    else:
        out = {"error": "unknown action"}

    sys.stdout.write(json.dumps(out, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
