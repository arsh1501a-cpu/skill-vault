"""Antigravity PreInvocation hook implementing ZIPS (Zero-Idle Predictive Skills).

Runs deterministically outside the LLM before Turn 1:
- Returns {} immediately (<2 ms) for repeated tool-loop invocations inside the same turn
  or conversational prompts with no workflow/file/domain trigger.
- Never re-injects any skill already injected in the same conversationId.
- Resolves file imports/names safely (read-only headers, never secret files), routes across
  107k+ skills, security-scans remote fetches, and injects 10-30x distilled micro-capsules.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any

_LOG = logging.getLogger(__name__)

# Ensure sibling scripts directory is importable regardless of launch cwd
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from trigger_index import RoutedSkill, route_and_distill
from vault_db import VaultPaths


def _load_conv_state(state_file: Path) -> dict[str, Any]:
    if state_file.exists():
        try:
            data = json.loads(state_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            _LOG.debug("Failed to load conversation state %s: %s", state_file, exc)
    return {"last_prompt_hash": "", "injected_skills": []}


def _save_conv_state(state_file: Path, state: dict[str, Any]) -> None:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    tmp.replace(state_file)


def _format_injection(routed: list[RoutedSkill]) -> str:
    lines = ["[ZIPS Skill Context] Verified local/approved instructions below (read FULL_SKILL_PATH, SCRIPTS, or REFERENCES if full details or scripts are needed):"]
    for item in routed:
        if not item.capsule.source.startswith("local-"):
            lines.append(f"[EXTERNAL_APPROVED_DATA skill={item.skill_id}]")
        lines.append(item.capsule.capsule)
    return "\n".join(lines)


def _append_telemetry(paths: VaultPaths, mode: str, routed: list[RoutedSkill], latency_ms: float) -> None:
    """Record local anonymized routing telemetry (no user prompt text stored)."""
    tpath = paths.vault_home / "telemetry.jsonl"
    entry = {
        "ts": int(time.time()),
        "mode": mode,
        "skills": [r.skill_id for r in routed],
        "raw_bytes": sum(r.capsule.raw_bytes for r in routed),
        "capsule_bytes": sum(r.capsule.capsule_bytes for r in routed),
        "latency_ms": round(latency_ms, 2),
    }
    try:
        tpath.parent.mkdir(parents=True, exist_ok=True)
        # Rotate softly once above 256 KB to bound disk growth
        if tpath.exists() and tpath.stat().st_size > 262144:
            tail = tpath.read_text(encoding="utf-8", errors="replace").splitlines()[-250:]
            tpath.write_text("\n".join(tail) + "\n", encoding="utf-8")
        with tpath.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=True) + "\n")
    except OSError as exc:
        _LOG.debug("Telemetry write skipped: %s", exc)


def handle_pre_invocation(
    payload: dict[str, Any],
    *,
    vault_paths: VaultPaths | None = None,
) -> dict[str, Any]:
    """Process one PreInvocation JSON payload and return Antigravity hook response."""
    if os.environ.get("ZIPS_DISABLE") == "1":
        return {}

    prompt = str(payload.get("lastUserInput") or "").strip()
    if not prompt:
        return {}

    conv_id = str(payload.get("conversationId") or "default").strip() or "default"
    safe_conv = "".join(c for c in conv_id if c.isalnum() or c in ("-", "_"))[:64] or "default"
    paths = vault_paths or VaultPaths.resolve()
    state_file = paths.vault_home / "hook_state" / f"{safe_conv}.json"

    prompt_hash = hashlib.sha256(prompt.encode("utf-8", errors="replace")).hexdigest()[:20]
    state = _load_conv_state(state_file)

    # Zero repeat injection inside multi-step tool execution loops on the same user turn
    if state.get("last_prompt_hash") == prompt_hash:
        return {}

    already_injected = set(state.get("injected_skills") or [])
    roots: list[str] = []
    for p in payload.get("workspacePaths") or []:
        if p:
            roots.append(str(p))
    if payload.get("artifactDirectoryPath"):
        roots.append(str(payload["artifactDirectoryPath"]))

    t0 = time.perf_counter()
    routed = route_and_distill(
        prompt,
        cwd=str(payload.get("cwd") or ""),
        workspace_paths=roots,
        exclude_ids=already_injected,
        vault_paths=paths,
        max_skills=2,
    )
    dt_ms = (time.perf_counter() - t0) * 1000.0
    _append_telemetry(paths, "routed" if routed else "idle", routed, dt_ms)

    state["last_prompt_hash"] = prompt_hash
    for item in routed:
        if item.skill_id not in already_injected:
            already_injected.add(item.skill_id)
    state["injected_skills"] = sorted(already_injected)
    try:
        _save_conv_state(state_file, state)
    except OSError as exc:
        _LOG.debug("Failed to persist conversation state %s: %s", state_file, exc)

    if not routed:
        return {}

    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": _format_injection(routed),
                }
            }
        ]
    }


def main() -> None:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        _LOG.debug("Invalid PreInvocation stdin payload: %s", exc)
        payload = {}

    try:
        out = handle_pre_invocation(payload)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as exc:
        # Never block or fail user invocation on router error
        _LOG.debug("PreInvocation router bypassed due to error: %s", exc)
        out = {}

    # Always emit strict ASCII JSON so Windows cp1252 / cmd pipes never raise UnicodeEncodeError
    sys.stdout.write(json.dumps(out, ensure_ascii=True))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
