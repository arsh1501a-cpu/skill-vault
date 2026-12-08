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


def install_antigravity(gemini_dir: Path, *, fetch_remote: bool = False) -> Path:
    plugin_dest = gemini_dir / "config" / "plugins" / "skill-vault"
    _copy_runtime_tree(plugin_dest, sys.executable)

    sys.path.insert(0, str(plugin_dest / "scripts"))
    from trigger_index import ensure_trigger_index
    from vault_db import SkillVault, VaultPaths

    paths = VaultPaths.resolve(gemini_config_dir=gemini_dir / "config")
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

        paths = VaultPaths.resolve(gemini_config_dir=gemini_dir / "config")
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
        help="Fetch public remote catalog (~107k skills) over HTTPS during install",
    )
    parser.add_argument("--uninstall", action="store_true", help="Remove installed Skill Vault plugin/extension")
    args = parser.parse_args(argv)

    gdir = Path(args.gemini_dir)
    if args.uninstall:
        removed: list[str] = []
        for p in (gdir / "config" / "plugins" / "skill-vault", gdir / "extensions" / "skill-vault"):
            if p.exists():
                shutil.rmtree(p)
                removed.append(str(p))
        print(json.dumps({"uninstalled": removed}, indent=2))
        return 0

    results: dict[str, str] = {}
    if args.target in ("antigravity", "all"):
        results["antigravity_plugin"] = str(install_antigravity(gdir, fetch_remote=args.fetch_remote))
    if args.target in ("gemini-cli", "all"):
        results["gemini_cli_extension"] = str(install_gemini_cli(gdir, fetch_remote=args.fetch_remote))

    print(json.dumps({"status": "installed", "targets": results}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
