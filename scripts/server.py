"""Pure-stdlib JSON-RPC 2.0 stdio MCP server (and CLI) for Skill Vault."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

# Ensure scripts directory is importable regardless of cwd.
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from vault_db import SkillVault

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "skill-vault-router", "version": "1.0.0"}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search",
        "description": "Search 107k+ catalog and local plugin skills with BM25; returns compact top matches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Short search keywords."},
                "source": {"type": "string", "description": "Optional source filter (e.g. local-plugin, ClawHub, skills.sh, GitHub)."},
                "category": {"type": "string", "description": "Optional category or plugin name."},
                "local_only": {"type": "boolean", "default": False, "description": "Limit to already-installed local skills."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 15, "default": 5},
                "page": {"type": "integer", "minimum": 1, "default": 1},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "load",
        "description": "Fetch, security-scan, and return the local SKILL.md path for one skill ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "skill_id": {"type": "string", "description": "Exact id returned by search."},
                "include_body": {"type": "boolean", "default": False, "description": "Only set true if needed inline; prefer reading path in a subagent."},
                "force_fetch": {"type": "boolean", "default": False},
            },
            "required": ["skill_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "refresh",
        "description": "Rebuild the local SQLite FTS5 index and optionally refresh the remote catalog with ETag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fetch_remote": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
    },
]


def _text_result(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    res: dict[str, Any] = {"content": [{"type": "text", "text": text}]}
    if is_error:
        res["isError"] = True
    return res


def handle_rpc_request(msg: dict[str, Any], vault: SkillVault) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 MCP message and return response dict or None for notifications."""
    if not isinstance(msg, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}

    req_id = msg.get("id")
    method = msg.get("method")
    raw_params = msg.get("params")
    params = raw_params if isinstance(raw_params, dict) else {}

    # Notifications have no id and must not receive a response.
    if req_id is None:
        return None

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method != "tools/call":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    tool_name = str(params.get("name") or "")
    args = params.get("arguments")
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32602, "message": "Tool arguments must be an object"},
        }

    try:
        if tool_name == "search":
            allowed_keys = {"query", "source", "category", "local_only", "limit", "page"}
            unknown = set(args) - allowed_keys
            if unknown:
                return {"jsonrpc": "2.0", "id": req_id, "result": _text_result(f"Unknown args: {sorted(unknown)}", is_error=True)}
            if "query" not in args or not isinstance(args["query"], str):
                return {"jsonrpc": "2.0", "id": req_id, "result": _text_result("Missing string argument: query", is_error=True)}
            out = vault.search(
                args["query"],
                source=args.get("source"),
                category=args.get("category"),
                local_only=bool(args.get("local_only", False)),
                limit=int(args.get("limit", 5)),
                page=int(args.get("page", 1)),
            )
            return {"jsonrpc": "2.0", "id": req_id, "result": _text_result(out)}

        if tool_name == "load":
            allowed_keys = {"skill_id", "include_body", "force_fetch"}
            unknown = set(args) - allowed_keys
            if unknown:
                return {"jsonrpc": "2.0", "id": req_id, "result": _text_result(f"Unknown args: {sorted(unknown)}", is_error=True)}
            sid = str(args.get("skill_id") or "").strip()
            if not sid:
                return {"jsonrpc": "2.0", "id": req_id, "result": _text_result("Missing argument: skill_id", is_error=True)}
            out = vault.load(
                sid,
                include_body=bool(args.get("include_body", False)),
                force_fetch=bool(args.get("force_fetch", False)),
            )
            return {"jsonrpc": "2.0", "id": req_id, "result": _text_result(out)}

        if tool_name == "refresh":
            allowed_keys = {"fetch_remote"}
            unknown = set(args) - allowed_keys
            if unknown:
                return {"jsonrpc": "2.0", "id": req_id, "result": _text_result(f"Unknown args: {sorted(unknown)}", is_error=True)}
            out = vault.refresh(fetch_remote=bool(args.get("fetch_remote", False)))
            return {"jsonrpc": "2.0", "id": req_id, "result": _text_result(out)}

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32602, "message": f"Unknown tool: {tool_name}"},
        }
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        return {"jsonrpc": "2.0", "id": req_id, "result": _text_result(f"{tool_name} error: {exc}", is_error=True)}


def run_stdio_server(vault: SkillVault) -> int:
    """Serve newline-delimited JSON-RPC 2.0 MCP messages over stdin/stdout."""
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except ValueError as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            sys.stdout.write(json.dumps(err, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue

        resp = handle_rpc_request(msg, vault)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entrypoint: run MCP stdio server by default or handle diagnostic CLI subcommands."""
    args = argv if argv is not None else sys.argv[1:]
    vault = SkillVault()
    if not args:
        return run_stdio_server(vault)
    cmd = args[0]
    if cmd == "index":
        print(json.dumps(vault.rebuild_index(), indent=2))
        return 0
    if cmd == "search" and len(args) >= 2:
        print(json.dumps(vault.search(" ".join(args[1:])), indent=2, ensure_ascii=False))
        return 0
    if cmd == "load" and len(args) >= 2:
        print(json.dumps(vault.load(args[1]), indent=2, ensure_ascii=False))
        return 0
    print("Usage: server.py [index | search <query> | load <skill_id>]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
