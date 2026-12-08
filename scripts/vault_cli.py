"""Unified CLI for Skill Vault (ZIPS Engine)."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from distiller import distill_skill
from trigger_index import (
    ensure_trigger_index,
    route_and_distill,
    suggest_unapproved_remote,
)
from vault_db import (
    SkillVault,
    VaultPaths,
    approve_skill,
    install_skill_native,
    load_trust_config,
    save_trust_config,
)
from vault_offload import audit_plugins, offload_plugins, restore_plugins


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="skill-vault",
        description="Zero-Idle Predictive Skill Router & Symbolic Telegraph Distiller",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ref = sub.add_parser("refresh", help="Index local/builtin skills and optionally fetch remote catalog")
    p_ref.add_argument("--remote", action="store_true", help="Fetch remote catalog over HTTPS")

    p_search = sub.add_parser("search", help="Search indexed skills via SQLite FTS5 BM25")
    p_search.add_argument("query")
    p_search.add_argument("--limit", type=int, default=8)
    p_search.add_argument("--source", default=None)

    p_dist = sub.add_parser("distill", help="Distill a specific skill ID into a Telegraph capsule")
    p_dist.add_argument("skill_id")
    p_dist.add_argument("--max-chars", type=int, default=500)

    p_route = sub.add_parser("route", help="Simulate deterministic ZIPS routing for a prompt")
    p_route.add_argument("prompt")
    p_route.add_argument("--cwd", default=os.getcwd())
    p_route.add_argument("--mode", choices=("adaptive", "capsule", "full"), default=None)
    p_route.add_argument("--allow-remote", action="store_true", help="Include unapproved remote skills in simulation")

    p_inst = sub.add_parser("install-skill", help="Scan & install a skill natively into ~/.gemini/config/skills or .agents/skills")
    p_inst.add_argument("skill_id")
    p_inst.add_argument("--scope", choices=("user", "project"), default="user")
    p_inst.add_argument("--cwd", default=os.getcwd())

    p_app = sub.add_parser("approve", help="Preflight-scan & approve a remote skill for PreInvocation routing")
    p_app.add_argument("skill_id")

    sub.add_parser("install-starter", help="Copy bundled MIT starter skills into vault custom index (0 idle overhead)")

    p_trust = sub.add_parser("trust", help="Inspect or update PreInvocation trust & injection mode policy")
    p_trust.add_argument("--allow-remote", action="store_true")
    p_trust.add_argument("--local-only", action="store_true")
    p_trust.add_argument("--mode", choices=("adaptive", "capsule", "full"), default=None)

    sub.add_parser("audit-plugins", help="Measure static Turn-1 prompt bloat across installed plugins")

    p_off = sub.add_parser("offload-pure", help="Reversibly set pure-knowledge plugins dormant in config.json")
    p_off.add_argument("--backup", required=True, help="Backup path for verbatim config.json restore")

    p_rest = sub.add_parser("restore-plugins", help="Restore config.json verbatim from backup")
    p_rest.add_argument("--backup", required=True)

    p_ui = sub.add_parser("ui", help="Launch standalone Skill Vault dashboard on 127.0.0.1")
    p_ui.add_argument("--port", type=int, default=8765)

    args = parser.parse_args(argv)
    paths = VaultPaths.resolve()
    vault = SkillVault(paths=paths)
    if args.cmd not in ("refresh", "audit-plugins", "restore-plugins") and not paths.db_path.exists():
        vault.refresh(fetch_remote=False)
        ensure_trigger_index(paths.db_path)

    if args.cmd == "refresh":
        res = vault.refresh(fetch_remote=args.remote)
        ensure_trigger_index(paths.db_path)
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "search":
        print(json.dumps(vault.search(args.query, source=args.source, limit=args.limit), indent=2))
        return 0

    if args.cmd == "distill":
        loaded = vault.load(args.skill_id)
        if loaded.get("status") != "READY":
            print(json.dumps(loaded, indent=2))
            return 1
        raw_md = Path(loaded["path"]).read_text(encoding="utf-8", errors="replace")
        cap = distill_skill(
            args.skill_id,
            loaded.get("name", args.skill_id),
            loaded.get("src", "unknown"),
            raw_md,
            local_path=None,
            cache_dir=paths.vault_home / "distilled",
            max_chars=args.max_chars,
        )
        print(
            json.dumps(
                {
                    "skill_id": cap.skill_id,
                    "raw_bytes": cap.raw_bytes,
                    "capsule_bytes": cap.capsule_bytes,
                    "ratio": round(cap.raw_bytes / max(cap.capsule_bytes, 1), 2),
                    "capsule": cap.capsule,
                },
                indent=2,
            )
        )
        return 0

    if args.cmd == "route":
        hits = route_and_distill(
            args.prompt,
            cwd=args.cwd,
            workspace_paths=[args.cwd],
            vault_paths=paths,
            allow_remote_inject=True if args.allow_remote else None,
            mode=args.mode,
        )
        suggestions = [] if args.allow_remote else suggest_unapproved_remote(
            args.prompt, cwd=args.cwd, workspace_paths=[args.cwd], vault_paths=paths
        )
        out = [
            {
                "skill_id": h.skill_id,
                "score": h.score,
                "channel": h.channel,
                "mode": h.capsule.mode,
                "raw_bytes": h.capsule.raw_bytes,
                "capsule_bytes": h.capsule.capsule_bytes,
                "capsule": h.capsule.capsule,
            }
            for h in hits
        ]
        if suggestions and not out:
            print(json.dumps({"matched": [], "discoverable_unapproved_remote": suggestions}, indent=2))
        else:
            print(json.dumps(out, indent=2))
        return 0

    if args.cmd == "install-skill":
        res = install_skill_native(paths, args.skill_id, scope=args.scope, cwd=args.cwd)
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "INSTALLED_NATIVE" else 1

    if args.cmd == "approve":
        res = approve_skill(paths, args.skill_id)
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "APPROVED" else 1

    if args.cmd == "install-starter":
        repo_skills = _SCRIPT_DIR.parent / "skills"
        dst = paths.custom_dir / "skill-vault-starter"
        if repo_skills.is_dir():
            shutil.copytree(repo_skills, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        summary = vault.refresh(fetch_remote=False)
        ensure_trigger_index(paths.db_path)
        print(json.dumps(summary, indent=2))
        return 0

    if args.cmd == "trust":
        cfg = load_trust_config(paths)
        if args.allow_remote:
            cfg["allow_remote_inject"] = True
        if args.local_only:
            cfg["allow_remote_inject"] = False
        if args.mode:
            cfg["injection_mode"] = args.mode
        save_trust_config(paths, cfg)
        print(json.dumps(cfg, indent=2))
        return 0

    if args.cmd == "audit-plugins":
        print(json.dumps(audit_plugins(), indent=2))
        return 0

    if args.cmd == "offload-pure":
        targets = [r["name"] for r in audit_plugins() if r["pure_knowledge"] and r["enabled"]]
        print(json.dumps(offload_plugins(targets, Path(args.backup)), indent=2))
        return 0

    if args.cmd == "restore-plugins":
        ok = restore_plugins(Path(args.backup))
        print(json.dumps({"restored": ok}))
        return 0 if ok else 1

    if args.cmd == "ui":
        server_js = _SCRIPT_DIR.parent / "sidecars" / "zips_ui" / "server.mjs"
        proc = subprocess.run(["node", str(server_js), "--port", str(args.port)], check=False)
        return proc.returncode

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
