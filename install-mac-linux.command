#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

echo "===================================================="
echo "  Skill Vault (ZIPS v2) - Easy 1-Click Installer"
echo "===================================================="

if command -v python3 >/dev/null 2>&1; then
  PY_CMD="python3"
elif command -v python >/dev/null 2>&1; then
  PY_CMD="python"
else
  echo "[ERROR] Python 3.10+ not found. Please install Python 3 first."
  exit 1
fi

echo "[1/2] Installing Skill Vault plugin and refreshing skill directory..."
if ! "$PY_CMD" -B install.py --target antigravity --fetch-remote; then
  echo "[WARN] Remote fetch failed (maybe offline?). Installing local skills only..."
  "$PY_CMD" -B install.py --target antigravity
fi

echo "[2/2] Installed! Starting Skill Vault UI on http://127.0.0.1:8765 (Ctrl+C to stop)..."
if command -v open >/dev/null 2>&1; then
  (sleep 1 && open "http://127.0.0.1:8765") &
elif command -v xdg-open >/dev/null 2>&1; then
  (sleep 1 && xdg-open "http://127.0.0.1:8765") &
fi
"$PY_CMD" -B scripts/vault_cli.py ui --port 8765
