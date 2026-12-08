"""Bucket #1 Static Prompt Audit & Reversible Dormant-Plugin Offloader.

Measures per-plugin static Turn-1 prompt bytes (frontmatter, always-on rules,
subagent definitions, MCP headers) in descending order and safely toggles
pure-knowledge plugins between static eager loading and ZIPS on-demand vault
routing, with exact atomic config.json backup/restore.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def _resolve_default_config_dir() -> Path:
    return Path.home() / ".gemini" / "config"


def audit_plugins(config_dir: Path | None = None) -> list[dict[str, Any]]:
    """Measure static Turn-1 footprint of every installed plugin sorted descending."""
    cfg_dir = config_dir or _resolve_default_config_dir()
    cfg_file = cfg_dir / "config.json"
    cfg: dict[str, Any] = {}
    if cfg_file.exists():
        cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
    raw_plugins = cfg.get("plugins")
    plugin_cfg = raw_plugins if isinstance(raw_plugins, dict) else {}

    pdir = cfg_dir / "plugins"
    rows: list[dict[str, Any]] = []
    if not pdir.exists():
        return rows

    for p in sorted(pdir.iterdir()):
        if not p.is_dir() or p.name == "skill-vault":
            continue
        raw_entry = plugin_cfg.get(p.name)
        p_entry = raw_entry if isinstance(raw_entry, dict) else {}
        enabled = p_entry.get("enabled") is not False

        fm_chars = 0
        skill_count = 0
        skill_bytes = 0
        for sk in p.rglob("SKILL.md"):
            txt = sk.read_text(encoding="utf-8", errors="replace")
            skill_bytes += len(txt.encode("utf-8", errors="replace"))
            skill_count += 1
            if txt.startswith("---"):
                end = txt.find("\n---", 3)
                if end != -1:
                    fm_chars += end

        rules_always_chars = 0
        rules_cond_chars = 0
        if (p / "rules").exists():
            for r in (p / "rules").glob("*.md"):
                txt = r.read_text(encoding="utf-8", errors="replace")
                if "trigger: model_decision" in txt[:300]:
                    rules_cond_chars += len(txt)
                else:
                    rules_always_chars += len(txt)

        agents_chars = 0
        if (p / "agents").exists():
            for a in (p / "agents").glob("*.md"):
                agents_chars += len(a.read_text(encoding="utf-8", errors="replace"))

        has_mcp = (p / "mcp_config.json").exists() or (p / "mcp.json").exists()
        has_sidecars = (p / "sidecars").exists() and any((p / "sidecars").iterdir())
        static_prompt_chars = fm_chars + rules_always_chars + agents_chars

        rows.append(
            {
                "name": p.name,
                "enabled": enabled,
                "static_prompt_chars": static_prompt_chars,
                "fm_chars": fm_chars,
                "rules_always_chars": rules_always_chars,
                "rules_cond_chars": rules_cond_chars,
                "agents_chars": agents_chars,
                "skill_count": skill_count,
                "skill_bytes": skill_bytes,
                "has_mcp": has_mcp,
                "has_sidecars": has_sidecars,
                "pure_knowledge": (not has_mcp and not has_sidecars),
            }
        )

    rows.sort(key=lambda item: -item["static_prompt_chars"])
    return rows


def offload_plugins(
    target_names: list[str],
    backup_path: Path,
    *,
    config_dir: Path | None = None,
) -> dict[str, Any]:
    """Back up config.json verbatim and set enabled=false for specified plugins."""
    cfg_dir = config_dir or _resolve_default_config_dir()
    cfg_file = cfg_dir / "config.json"
    raw = cfg_file.read_text(encoding="utf-8")
    if not backup_path.exists():
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        backup_path.write_text(raw, encoding="utf-8")

    cfg = json.loads(raw)
    plugins_sec = cfg.setdefault("plugins", {})
    changed: list[str] = []
    for name in target_names:
        entry = plugins_sec.setdefault(name, {})
        if not isinstance(entry, dict):
            entry = {}
            plugins_sec[name] = entry
        if entry.get("enabled") is not False:
            entry["enabled"] = False
            changed.append(name)

    tmp = cfg_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(cfg_file)
    return {"backup": str(backup_path), "disabled": changed}


def restore_plugins(backup_path: Path, *, config_dir: Path | None = None) -> bool:
    """Restore config.json verbatim from backup_path."""
    if not backup_path.exists():
        return False
    cfg_dir = config_dir or _resolve_default_config_dir()
    cfg_file = cfg_dir / "config.json"
    raw = backup_path.read_text(encoding="utf-8")
    tmp = cfg_file.with_suffix(".tmp")
    tmp.write_text(raw, encoding="utf-8")
    tmp.replace(cfg_file)
    return True


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "audit"
    if cmd == "audit":
        for r in audit_plugins():
            kind = "PURE_KNOWLEDGE" if r["pure_knowledge"] else ("MCP" if r["has_mcp"] else "SIDECAR")
            print(
                f"{r['name']:26s} en={r['enabled']!s:5s} {kind:14s} "
                f"static_c={r['static_prompt_chars']:6d} skills={r['skill_count']:2d}"
            )
    elif cmd == "offload" and len(sys.argv) >= 3:
        bkp = Path(sys.argv[2])
        names = sys.argv[3:] if len(sys.argv) > 3 else [
            r["name"] for r in audit_plugins() if r["pure_knowledge"] and r["enabled"]
        ]
        print(json.dumps(offload_plugins(names, bkp), indent=2))
    elif cmd == "restore" and len(sys.argv) >= 3:
        ok = restore_plugins(Path(sys.argv[2]))
        print(json.dumps({"restored": ok}))
