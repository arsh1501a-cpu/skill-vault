"""Unit tests for ZIPS (distiller, trigger_index, pre_invoke_hook, vault_offload)."""

from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from distiller import distill_or_adapt, distill_skill, parse_frontmatter
from pre_invoke_hook import handle_pre_invocation
from trigger_index import (
    ensure_trigger_index,
    inspect_mentioned_files,
    route_and_distill,
    suggest_unapproved_remote,
)
from vault_db import VaultPaths, approve_skill, load_trust_config
from vault_offload import audit_plugins, offload_plugins, restore_plugins


def _build_temp_vault(tmp: Path) -> tuple[VaultPaths, Path]:
    vault_home = tmp / "vault"
    cfg_dir = tmp / "cfg"
    builtin_dir = tmp / "builtin"
    ws_dir = tmp / "workspace"
    (vault_home / "cache").mkdir(parents=True)
    cfg_dir.mkdir(parents=True)
    builtin_dir.mkdir(parents=True)
    ws_dir.mkdir(parents=True)

    # Create sample flags-sdk local plugin skill
    flags_skill = cfg_dir / "plugins" / "vercel-plugin" / "skills" / "flags-sdk" / "SKILL.md"
    flags_skill.parent.mkdir(parents=True)
    flags_skill.write_text(
        """---
name: flags-sdk
description: Flags SDK guidance for Next.js and SvelteKit.
metadata:
  pathPatterns:
    - 'flags.ts'
  importPatterns:
    - '@vercel/flags'
    - 'flags/next'
  promptSignals:
    phrases:
      - 'flags explorer'
      - 'precompute flags'
    noneOf:
      - 'command-line flag'
---
# Flags SDK
> **Version note**: Renamed from `@vercel/flags` to `flags`.

## Rules
```ts
import { flag, evaluate } from 'flags/next';
// avoid: sequential await
const a = await flagA();
// prefer: batch evaluate
const [a, b] = await evaluate([flagA, flagB]);
```
Note: `dedupe` is not available in Pages Router.
""",
        encoding="utf-8",
    )

    # Sample remote cached dockerfile audit skill
    docker_skill = vault_home / "cache" / "docker_audit" / "SKILL.md"
    docker_skill.parent.mkdir(parents=True)
    docker_skill.write_text(
        """---
name: Dockerfile Audit
description: Static security auditor for Dockerfile security issues and CWE checks.
tags:
  - dockerfile
  - security
---
# Dockerfile Audit
## The Checks
| ID | Severity | Issue | CWE | Details |
|---|---|---|---|---|
| DF001 | CRITICAL | Running as root | CWE-250 | No USER directive |
| DF002 | HIGH | Unpinned base image | CWE-1395 | :latest tag |
| DF003 | CRITICAL | Secret in ENV | CWE-312 | Plaintext credentials |
""",
        encoding="utf-8",
    )

    # Sample workspace files (including secret .env that must NEVER be peeked)
    (ws_dir / "Dockerfile").write_text("FROM node:latest\nENV API_KEY=123\n", encoding="utf-8")
    (ws_dir / "flags.ts").write_text(
        "import { flag } from '@vercel/flags/next';\nexport const f = flag({ key: 'k', decide: () => true });\n",
        encoding="utf-8",
    )
    (ws_dir / ".env").write_text("TOP_SECRET=do_not_read\n", encoding="utf-8")

    db_path = vault_home / "skills_index.db"
    with contextlib.closing(sqlite3.connect(str(db_path))) as conn, conn:
        conn.executescript(
            """
            CREATE TABLE skills (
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
            CREATE VIRTUAL TABLE skills_fts USING fts5(
                id, name, tags, category, description,
                content='skills', content_rowid='rowid',
                tokenize='unicode61 tokenchars ''-_'''
            );
            """
        )
        rows = [
            (
                "plugin:vercel-plugin/flags-sdk",
                "flags-sdk",
                "local-plugin",
                "vercel-plugin",
                "flags vercel next",
                "Implement feature flags in Next.js with Flags SDK.",
                1,
                str(flags_skill),
                None,
                None,
                None,
                0,
            ),
            (
                "clawhub/phy-dockerfile-audit",
                "Dockerfile Audit",
                "ClawHub",
                "devops",
                "dockerfile docker security audit cwe",
                "Dockerfile static security auditor checking root user, :latest base image, ENV secrets.",
                0,
                str(docker_skill),
                "https://clawhub.ai/api/v1/skills/phy-dockerfile-audit/file?path=SKILL.md",
                "https://clawhub.ai/skills/phy-dockerfile-audit",
                "phy-dockerfile-audit",
                1,
            ),
        ]
        conn.executemany(
            """
            INSERT INTO skills (
                id, name, source, category, tags, description,
                is_local, local_path, download_url, source_url, install_identifier, fetchable
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.execute(
            "INSERT INTO skills_fts(skills_fts) VALUES('rebuild')"
        )
        conn.commit()

    paths = VaultPaths.resolve(
        vault_home=vault_home,
        gemini_config_dir=cfg_dir,
        builtin_dir=builtin_dir,
    )
    return paths, ws_dir


class ZipsTests(unittest.TestCase):
    def test_distiller_compresses_and_caches(self) -> None:
        raw_md = (
            "---\n"
            "name: demo\n"
            "metadata:\n"
            "  importPatterns:\n"
            "    - '@vercel/flags'\n"
            "---\n"
            "# Overview\nWelcome to this demo guide.\n" * 40
            + "## Rules\n"
            "| ID | Severity | Issue | CWE | Details |\n"
            "|---|---|---|---|---|\n"
            "| DF001 | CRITICAL | Running as root | CWE-250 | Never run as root |\n"
            "\n```ts\nimport { flag } from 'flags/next';\n// avoid: bad\nx()\n// prefer: good\ny()\n```\n"
        )
        with tempfile.TemporaryDirectory() as td:
            cdir = Path(td) / "distilled"
            first = distill_skill("demo/id", "demo", "ClawHub", raw_md, cache_dir=cdir, max_chars=500)
            self.assertFalse(first.from_cache)
            self.assertLessEqual(len(first.capsule), 500)
            self.assertIn("DF001", first.capsule)
            self.assertIn("flags/next", first.capsule)
            second = distill_skill("demo/id", "demo", "ClawHub", raw_md, cache_dir=cdir, max_chars=500)
            self.assertTrue(second.from_cache)
            self.assertEqual(first.capsule, second.capsule)

    def test_parse_frontmatter_signals(self) -> None:
        raw = "---\nname: x\nmetadata:\n  pathPatterns:\n    - 'flags.ts'\n  promptSignals:\n    allOf:\n      - [flag, precompute]\n---\nBody"
        _fm, body, sig = parse_frontmatter(raw)
        self.assertEqual(body, "Body")
        self.assertEqual(sig["path_patterns"], ["flags.ts"])
        self.assertEqual(sig["all_of"], [["flag", "precompute"]])

    def test_file_peeker_skips_secrets_and_reads_imports(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _paths, ws = _build_temp_vault(Path(td))
            prompt = f"Inspect {ws}: check Dockerfile, flags.ts, and .env"
            sigs = inspect_mentioned_files(prompt, str(ws), [str(ws)])
            names = [s.basename for s in sigs]
            self.assertIn("Dockerfile", names)
            self.assertIn("flags.ts", names)
            self.assertNotIn(".env", names)
            flag_sig = next(s for s in sigs if s.basename == "flags.ts")
            self.assertIn("@vercel/flags/next", flag_sig.imports)

            # Ensure Windows 8.3 short paths (e.g., C:\Users\RUNNER~1\...) still match path tokens
            tilde_sigs = inspect_mentioned_files(
                r"Review C:\Users\RUNNER~1\AppData\Local\Temp\ws/flags.ts cleanly",
                str(ws),
                [str(ws)],
            )
            self.assertIn("flags.ts", [s.basename for s in tilde_sigs])

    def test_hook_zero_idle_and_conversation_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            paths, ws = _build_temp_vault(Path(td))
            ensure_trigger_index(paths.db_path)

            # 1. Idle conversational Q&A -> {}
            idle_out = handle_pre_invocation(
                {"conversationId": "c1", "cwd": str(ws), "lastUserInput": "Explain HTTP 429 in 1 sentence."},
                vault_paths=paths,
            )
            self.assertEqual(idle_out, {})

            # 2. Active task prompt naming flags.ts -> injects flags-sdk once
            active_out = handle_pre_invocation(
                {
                    "conversationId": "c2",
                    "cwd": str(ws),
                    "workspacePaths": [str(ws)],
                    "lastUserInput": f"Review {ws}/flags.ts for Vercel Flags SDK issues.",
                },
                vault_paths=paths,
            )
            self.assertIn("injectSteps", active_out)
            msg = active_out["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("[flags-sdk]", msg)
            self.assertIn("flags/next:{flag,evaluate}", msg)

            # 3. Same prompt in same conversation (invocationNum > 0 loop) -> {}
            repeat_out = handle_pre_invocation(
                {
                    "conversationId": "c2",
                    "cwd": str(ws),
                    "workspacePaths": [str(ws)],
                    "lastUserInput": f"Review {ws}/flags.ts for Vercel Flags SDK issues.",
                },
                vault_paths=paths,
            )
            self.assertEqual(repeat_out, {})

            # 4. ZIPS_DISABLE=1 -> {}
            with mock.patch.dict(os.environ, {"ZIPS_DISABLE": "1"}):
                off_out = handle_pre_invocation(
                    {
                        "conversationId": "c3",
                        "cwd": str(ws),
                        "lastUserInput": "Review flags.ts",
                    },
                    vault_paths=paths,
                )
                self.assertEqual(off_out, {})

            # Verify brand names like Next.js alone aren't treated as missing file paths
            res = route_and_distill("Implement precompute flags and Flags Explorer in Next.js", cwd=str(ws), vault_paths=paths)
            self.assertEqual(len(res), 1)
            self.assertEqual(res[0].skill_id, "plugin:vercel-plugin/flags-sdk")

            # Verify cp1252 stdout encoding safety for ensure_ascii=True JSON output
            encoded_payload = json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": "✅ → —"}}]}, ensure_ascii=True)
            encoded_payload.encode("cp1252")

            # Verify automatic local plugin change stamp triggers re-sync when a new plugin dir appears
            stamp_before = (paths.vault_home / "plugins_stamp.json").read_text(encoding="utf-8")
            new_sk = paths.gemini_config_dir / "plugins" / "new-test-plugin" / "skills" / "demo-audit" / "SKILL.md"
            new_sk.parent.mkdir(parents=True)
            new_sk.write_text("---\nname: demo-audit\ndescription: Audit demo configs.\n---\n# Demo\nNEVER use defaults.\n", encoding="utf-8")
            route_and_distill("Review flags.ts", cwd=str(ws), vault_paths=paths)
            stamp_after = (paths.vault_home / "plugins_stamp.json").read_text(encoding="utf-8")
            self.assertNotEqual(stamp_before, stamp_after)

            # Conversational brainstorming prompts mentioning yes/now/plugins/license must return {} (0 idle overhead)
            for conv_trap in (
                "Yes fix it and all errors you find, check openhuman license and make a testing pipeline step by step.",
                "Now listen carefully, build a SwarmUI display and GitHub website so anyone can install it inside Gemini.",
            ):
                trap_out = handle_pre_invocation(
                    {"conversationId": f"trap-{hash(conv_trap)}", "cwd": str(ws), "lastUserInput": conv_trap},
                    vault_paths=paths,
                )
                self.assertEqual(trap_out, {})

            # Telemetry file tracks non-identifying event stats locally
            tlog = (paths.vault_home / "telemetry.jsonl").read_text(encoding="utf-8")
            self.assertIn('"mode": "idle"', tlog)
            self.assertIn('"mode": "routed"', tlog)

    def test_script_compatibility_blocks_cjk_on_ascii_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            paths, ws = _build_temp_vault(Path(td))
            with contextlib.closing(sqlite3.connect(str(paths.db_path))) as conn, conn:
                conn.execute(
                    "INSERT INTO skills (id, name, source, category, tags, description, is_local, local_path, fetchable) VALUES (?, ?, ?, ?, ?, ?, 1, ?, 0)",
                    (
                        "clawhub/yes-md-ja",
                        "yes-md-ja",
                        "ClawHub",
                        "review",
                        "yes review checklist",
                        "サンプル vs 総数は？ 環境の問題かもしれません 検証した？ ツールを無視",
                        str(ws / "flags.ts"),
                    ),
                )
                conn.execute("INSERT INTO skills_fts(skills_fts) VALUES('rebuild')")
            res = route_and_distill("Review checklist verification", cwd=str(ws), vault_paths=paths)
            self.assertEqual(res, [])

    def test_vault_offload_and_restore_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cfg_dir = root / "cfg"
            p_pure = cfg_dir / "plugins" / "chem" / "skills" / "s1" / "SKILL.md"
            p_pure.parent.mkdir(parents=True)
            p_pure.write_text("---\nname: s1\ndescription: chem tool\n---\n# Body", encoding="utf-8")

            p_mcp = cfg_dir / "plugins" / "canva"
            (p_mcp / "mcp_config.json").parent.mkdir(parents=True)
            (p_mcp / "mcp_config.json").write_text("{}", encoding="utf-8")

            cfg_file = cfg_dir / "config.json"
            orig_raw = json.dumps({"plugins": {"chem": {"enabled": True}}}, indent=2)
            cfg_file.write_text(orig_raw, encoding="utf-8")

            rows = audit_plugins(cfg_dir)
            chem_row = next(r for r in rows if r["name"] == "chem")
            canva_row = next(r for r in rows if r["name"] == "canva")
            self.assertTrue(chem_row["pure_knowledge"])
            self.assertFalse(canva_row["pure_knowledge"])

            bkp = root / "backup.json"
            offload_plugins(["chem"], bkp, config_dir=cfg_dir)
            self.assertFalse(json.loads(cfg_file.read_text(encoding="utf-8"))["plugins"]["chem"]["enabled"])
            self.assertTrue(restore_plugins(bkp, config_dir=cfg_dir))
            self.assertEqual(cfg_file.read_text(encoding="utf-8"), orig_raw)

    def test_sidecar_bridge_inspect_summary_and_simulate(self) -> None:
        bridge_path = Path(__file__).resolve().parent.parent / "sidecars" / "zips_ui" / "bridge.py"
        spec = importlib.util.spec_from_file_location("zips_ui_bridge", bridge_path)
        assert spec is not None and spec.loader is not None
        bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge)

        with tempfile.TemporaryDirectory() as td:
            paths, ws = _build_temp_vault(Path(td))
            summary = bridge.cmd_summary(paths)
            self.assertEqual(summary["total_skills"], 2)
            self.assertEqual(summary["local_skills"], 1)

            local_res = bridge.cmd_search(paths, "", "__local__", 10, 0)
            self.assertEqual(local_res["total"], 1)
            self.assertTrue(all(item["is_local"] for item in local_res["items"]))

            page1 = bridge.cmd_search(paths, "", None, 1, 0)
            page2 = bridge.cmd_search(paths, "", None, 1, 1)
            self.assertEqual(page1["total"], 2)
            self.assertEqual(len(page1["items"]), 1)
            self.assertEqual(len(page2["items"]), 1)
            self.assertNotEqual(page1["items"][0]["id"], page2["items"][0]["id"])

            inspected = bridge.cmd_inspect(paths, "plugin:vercel-plugin/flags-sdk", fetch=False)
            self.assertEqual(inspected["scan"]["status"], "PASS")
            self.assertGreater(inspected["raw_bytes"], inspected["capsule_bytes"])

            sim = bridge.cmd_simulate(paths, "Review flags.ts", str(ws))
            self.assertEqual(sim["mode"], "routed")
            self.assertTrue(any(m["skill_id"] == "plugin:vercel-plugin/flags-sdk" for m in sim["matched"]))

    def test_trust_default_blocks_unapproved_remote_and_adaptive_preserves_full(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            paths, ws = _build_temp_vault(Path(td))
            ensure_trigger_index(paths.db_path)

            # Default allow_remote_inject=False must NOT inject unapproved remote skill on Dockerfile
            cfg = load_trust_config(paths)
            self.assertFalse(cfg["allow_remote_inject"])
            blocked_default = route_and_distill("Audit Dockerfile for security", cwd=str(ws), vault_paths=paths)
            self.assertEqual(blocked_default, [])

            # Discovery suggestions remain available safely without injection
            suggestions = suggest_unapproved_remote("Audit Dockerfile for security", cwd=str(ws), vault_paths=paths)
            self.assertTrue(any(s["skill_id"] == "clawhub/phy-dockerfile-audit" for s in suggestions))

            # Explicit approval (using local mocked fetch for offline CI) enables safe injection
            docker_bytes = (paths.vault_home / "cache" / "docker_audit" / "SKILL.md").read_bytes()
            app = approve_skill(
                paths,
                "clawhub/phy-dockerfile-audit",
                fetcher=lambda _u: (200, {}, docker_bytes),
            )
            self.assertEqual(app["status"], "APPROVED")
            routed_after = route_and_distill("Audit Dockerfile for security", cwd=str(ws), vault_paths=paths)
            self.assertEqual(len(routed_after), 1)
            self.assertEqual(routed_after[0].skill_id, "clawhub/phy-dockerfile-audit")

            # Expanded workflow intent ('compare'/'explain') works on local triggers + slash mention works explicitly
            comp_hits = route_and_distill("Compare and explain Flags Explorer vs precompute flags", cwd=str(ws), vault_paths=paths)
            self.assertTrue(any(h.skill_id == "plugin:vercel-plugin/flags-sdk" for h in comp_hits))
            slash_hits = route_and_distill("/flags-sdk", cwd=str(ws), vault_paths=paths)
            self.assertTrue(any(h.skill_id == "plugin:vercel-plugin/flags-sdk" for h in slash_hits))

            # Adaptive mode injects lossless full SKILL.md + script/reference paths for procedural skill
            starter_dir = Path(__file__).resolve().parent.parent / "skills" / "docker-security-audit"
            raw_md = (starter_dir / "SKILL.md").read_text(encoding="utf-8")
            full_cap = distill_or_adapt(
                "local-custom:docker-security-audit",
                "docker-security-audit",
                "local-custom",
                raw_md,
                local_path=str(starter_dir / "SKILL.md"),
                skill_dir=starter_dir,
                mode="adaptive",
            )
            self.assertEqual(full_cap.mode, "full")
            self.assertIn("SCRIPTS:", full_cap.capsule)
            self.assertIn("REFERENCES:", full_cap.capsule)
            self.assertIn("check_dockerfile.py", full_cap.capsule)

    def test_installer_bundles_starter_and_uninstall_purges_data(self) -> None:
        import install as sv_install

        with tempfile.TemporaryDirectory() as td:
            gdir = Path(td) / ".gemini"
            rc = sv_install.main(["--gemini-dir", str(gdir), "--target", "antigravity"])
            self.assertEqual(rc, 0)
            self.assertTrue((gdir / "config" / "plugins" / "skill-vault" / "hooks.json").is_file())
            self.assertTrue((gdir / "config" / "skill-vault" / "skills_index.db").is_file())
            self.assertTrue((gdir / "config" / "skill-vault" / "custom" / "skill-vault-starter" / "docker-security-audit" / "SKILL.md").is_file())

            trust = json.loads((gdir / "config" / "skill-vault" / "trust.json").read_text(encoding="utf-8"))
            self.assertFalse(trust["allow_remote_inject"])

            rc_un = sv_install.main(["--gemini-dir", str(gdir), "--uninstall"])
            self.assertEqual(rc_un, 0)
            self.assertFalse((gdir / "config" / "plugins" / "skill-vault").exists())
            self.assertFalse((gdir / "config" / "skill-vault").exists())


if __name__ == "__main__":
    unittest.main()
