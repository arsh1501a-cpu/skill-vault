"""Cross-platform installer for Skill Vault (Antigravity / Gemini IDE & Gemini CLI)."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent


def _copy_runtime_tree(dest_dir: Path, python_exe: str) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "plugin.json", dest_dir / "plugin.json")
    shutil.copy2(REPO_ROOT / "LICENSE", dest_dir / "LICENSE")
    shutil.copy2(REPO_ROOT / "NOTICE.md", dest_dir / "NOTICE.md")

    for folder in ("scripts", "assets", "tests", "sidecars"):
        src_folder = REPO_ROOT / folder
        if src_folder.exists():
            # Use dirs_exist_ok=True so live Windows sidecar CWD handles never trigger WinError 32
            shutil.copytree(
                src_folder,
                dest_dir / folder,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".ruff_cache", ".pytest_cache"),
            )

    # Pin SKILL_VAULT_PYTHON in installed sidecar.json so virtualenvs resolve identically
    installed_sidecar = dest_dir / "sidecars" / "zips_ui" / "sidecar.json"
    if installed_sidecar.exists():
        sc_data = json.loads(installed_sidecar.read_text(encoding="utf-8"))
        sc_env = sc_data.setdefault("env", {})
        sc_env["SKILL_VAULT_PYTHON"] = python_exe
        installed_sidecar.write_text(json.dumps(sc_data, indent=2) + "\n", encoding="utf-8")

    # Resolve current OS python binary cleanly in hooks.json (escaped backslashes for cmd / POSIX)
    hook_cmd = f'"{python_exe}" -u scripts/pre_invoke_hook.py'
    if sys.platform == "win32":
        hook_cmd = f'"{python_exe}" -u scripts\\pre_invoke_hook.py'

    hooks_data = {
        "zips-skill-router": {
            "PreInvocation": [
                {
                    "type": "command",
                    "command": hook_cmd,
                    "timeout": 10,
                }
            ]
        }
    }
    (dest_dir / "hooks.json").write_text(json.dumps(hooks_data, indent=2) + "\n", encoding="utf-8")


def _install_bundled_starter_skills(
    vault_home: Path,
    gemini_dir: Path,
    *,
    native_skills: bool = False,
) -> int:
    """Copy bundled starter skills into ZIPS custom store (0 Turn-1 cost) or native skills/."""
    repo_skills = REPO_ROOT / "skills"
    if not repo_skills.is_dir():
        return 0
    starter_dst = vault_home / "custom" / "skill-vault-starter"
    shutil.copytree(
        repo_skills,
        starter_dst,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".ruff_cache"),
    )
    count = len([p for p in starter_dst.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()])
    if native_skills:
        native_root = gemini_dir / "config" / "skills"
        native_root.mkdir(parents=True, exist_ok=True)
        for item in repo_skills.iterdir():
            if item.is_dir() and (item / "SKILL.md").is_file():
                shutil.copytree(
                    item,
                    native_root / item.name,
                    dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
                )
    return count


def install_antigravity(
    gemini_dir: Path,
    *,
    fetch_remote: bool = False,
    allow_remote_inject: bool = False,
    injection_mode: str = "adaptive",
    native_starter_skills: bool = False,
) -> Path:
    plugin_dest = gemini_dir / "config" / "plugins" / "skill-vault"
    _copy_runtime_tree(plugin_dest, sys.executable)

    sys.path.insert(0, str(plugin_dest / "scripts"))
    from trigger_index import ensure_trigger_index
    from vault_db import SkillVault, VaultPaths, load_trust_config, save_trust_config

    paths = VaultPaths.resolve(
        vault_home=gemini_dir / "config" / "skill-vault",
        gemini_config_dir=gemini_dir / "config",
        builtin_dir=gemini_dir / "antigravity" / "builtin",
    )
    _install_bundled_starter_skills(paths.vault_home, gemini_dir, native_skills=native_starter_skills)
    trust = load_trust_config(paths)
    trust["allow_remote_inject"] = bool(allow_remote_inject)
    trust["injection_mode"] = injection_mode
    save_trust_config(paths, trust)

    vault = SkillVault(paths=paths)
    vault.refresh(fetch_remote=fetch_remote)
    ensure_trigger_index(paths.db_path)
    return plugin_dest


def install_gemini_cli(gemini_dir: Path, *, fetch_remote: bool = False) -> Path:
    ext_dest = gemini_dir / "extensions" / "skill-vault"
    _copy_runtime_tree(ext_dest, sys.executable)

    # Generate clean Gemini CLI extension manifest using stdio bridge
    ext_manifest = {
        "name": "skill-vault",
        "version": "1.0.0",
        "description": "Zero-Idle Predictive Skill Vault & Telemetry Sidecar",
        "mcpServers": {
            "skill-vault": {
                "command": sys.executable,
                "args": ["-u", str(ext_dest / "scripts" / "server.py")],
            }
        },
    }
    (ext_dest / "gemini-extension.json").write_text(
        json.dumps(ext_manifest, indent=2) + "\n", encoding="utf-8"
    )
    if fetch_remote:
        sys.path.insert(0, str(ext_dest / "scripts"))
        from vault_db import SkillVault, VaultPaths

        paths = VaultPaths.resolve(
            vault_home=gemini_dir / "config" / "skill-vault",
            gemini_config_dir=gemini_dir / "config",
            builtin_dir=gemini_dir / "antigravity" / "builtin",
        )
        SkillVault(paths=paths).refresh(fetch_remote=True)
    return ext_dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install Skill Vault (ZIPS) cleanly.")
    parser.add_argument(
        "--target",
        choices=("antigravity", "gemini-cli", "all"),
        default="antigravity",
        help="Runtime target (default: antigravity)",
    )
    parser.add_argument(
        "--gemini-dir",
        default=str(Path.home() / ".gemini"),
        help="Target .gemini home directory (default: ~/.gemini)",
    )
    parser.add_argument(
        "--fetch-remote",
        action="store_true",
        help="Index public remote catalog (~107k entries) over HTTPS for discovery/search",
    )
    parser.add_argument(
        "--allow-remote-inject",
        action="store_true",
        help="Allow auto-injecting unapproved remote skills during PreInvocation (default: local & approved only)",
    )
    parser.add_argument(
        "--mode",
        choices=("adaptive", "capsule", "full"),
        default="adaptive",
        help="Prompt injection mode: adaptive (lossless for procedural/scripts, capsule for big docs), capsule, or full",
    )
    parser.add_argument(
        "--native-starter-skills",
        action="store_true",
        help="Also copy bundled starter skills into ~/.gemini/config/skills/ for native /<name> slash activation",
    )
    parser.add_argument("--uninstall", action="store_true", help="Remove installed Skill Vault plugin, extension, and local data")
    parser.add_argument(
        "--keep-data",
        action="store_true",
        help="When used with --uninstall, keep ~/.gemini/config/skill-vault database and telemetry",
    )
    args = parser.parse_args(argv)

    gdir = Path(args.gemini_dir)
    if args.uninstall:
        removed: list[str] = []
        targets = [gdir / "config" / "plugins" / "skill-vault", gdir / "extensions" / "skill-vault"]
        if not args.keep_data:
            targets.append(gdir / "config" / "skill-vault")
        for p in targets:
            if p.exists():
                shutil.rmtree(p)
                removed.append(str(p))
        print(json.dumps({"uninstalled": removed}, indent=2))
        return 0

    results: dict[str, str] = {}
    if args.target in ("antigravity", "all"):
        results["antigravity_plugin"] = str(
            install_antigravity(
                gdir,
                fetch_remote=args.fetch_remote,
                allow_remote_inject=args.allow_remote_inject,
                injection_mode=args.mode,
                native_starter_skills=args.native_starter_skills,
            )
        )
    if args.target in ("gemini-cli", "all"):
        results["gemini_cli_extension"] = str(install_gemini_cli(gdir, fetch_remote=args.fetch_remote))

    print(
        json.dumps(
            {
                "status": "installed",
                "targets": results,
                "security_default": "local_and_approved_only" if not args.allow_remote_inject else "remote_inject_enabled",
                "injection_mode": args.mode,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
