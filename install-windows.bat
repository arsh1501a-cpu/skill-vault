@echo off
setlocal
cd /d "%~dp0"
echo ====================================================
echo   Skill Vault ^(ZIPS v2^) - Easy 1-Click Installer
echo   0 idle tokens · 107k+ public & local skills
echo ====================================================
echo.

where python >nul 2>nul
if %errorlevel%==0 (
  set "PY_CMD=python"
) else (
  where py >nul 2>nul
  if %errorlevel%==0 (
    set "PY_CMD=py -3"
  ) else (
    echo [ERROR] Python 3.10+ was not found on this PC.
    echo Please install Python from https://www.python.org/downloads/ ^(check "Add python to PATH"^) and run this again.
    pause
    exit /b 1
  )
)

echo [1/2] Installing Skill Vault plugin and refreshing local + remote skill directory...
%PY_CMD% -B install.py --target antigravity --fetch-remote
if not %errorlevel%==0 (
  echo.
  echo [WARN] Remote catalog fetch failed ^(maybe offline?^). Falling back to local-only setup...
  %PY_CMD% -B install.py --target antigravity
  if not %errorlevel%==0 (
    echo [ERROR] Installation failed.
    pause
    exit /b 1
  )
)

echo.
echo [2/2] Done! Skill Vault is installed inside Antigravity IDE.
echo - Reload or restart Antigravity IDE, then ask Antigravity to open Skill Vault UI!
echo - Optional: Starting local browser dashboard now on http://127.0.0.1:8765 ^(close window anytime^)...
start "" "http://127.0.0.1:8765"
%PY_CMD% -B scripts\vault_cli.py ui --port 8765
pause
