<div align="center">
  <img src="./assets/logo.svg" alt="Skill Vault Logo" width="84" height="84" />
  <h1>Skill Vault (ZIPS v2)</h1>
  <p><strong>107,000+ Agent Skills. Zero Idle Tokens.</strong></p>
  <p>Zero-Idle Predictive Skill Router, Symbolic Telegraph Compiler, AST Security Scanner &amp; SwarmUI-Style AuxPane Console for Antigravity and Gemini CLI.</p>
  <p>
    <a href="./LICENSE">MIT License</a> ·
    <a href="./docs/BENCHMARKS.md">Empirical Benchmarks</a> ·
    <a href="./docs/CASE_STUDY.md">Engineering Case Study</a> ·
    <a href="./SECURITY.md">Security Policy</a> ·
    <a href="./NOTICE.md">Third-Party Notices</a>
  </p>
</div>

---

> **Important Disclaimer:** Deterministic pre-inference routing and `<= 500 B` Telegraph compression are heuristics designed for speed and token efficiency — they **can miss implicit requirements or omit edge-case nuances** present in full documentation. Always verify security-critical, production, or destructive actions against primary upstream sources. Provided "AS IS" under the [MIT License](./LICENSE).

---

## Why Skill Vault?

Loading AI agent manuals upfront wastes thousands of tokens on every turn. Yet traditional MCP skill routers (`search_skills` / `load_skill` tools) often perform **even worse**, burning **+87.7% more total tokens** (`213,722` vs `113,886`) on static schema bloat and extra tool-discovery turns.

**Skill Vault (ZIPS v2)** moves discovery *before Turn 1*:

1. **Zero MCP Schema Tax (`PreInvocation` Hook):** Adds **0** tools to `<mcp_servers>` and **0** static lines to `AGENTS.md`. Normal chat or factual prompts receive `{}` with **0 injected skill tokens**.
2. **Multi-Channel Workspace & Import Peeker:** Safely inspects workspace signals and non-secret file imports (explicitly skipping `.env`, `*secret*`, `*credential*`, SSH keys, and certificates) before Turn 1 starts.
3. **Symbolic Telegraph Compiler (`<= 500 B`):** Distills verbose `10 KB – 26 KB` `SKILL.md` guides by **20x–52x** into compact invariants (`CWE` audit rules, breaking import renames, deontic constraints).
4. **Defense-in-Depth Security:** Blocks SSRF via strict HTTPS origin allowlists (`scripts/catalog_url.py`) and scans remote skills statically for `curl | bash`, obfuscation, or hidden prompt injections before caching (`scripts/scanner.py`).
5. **SwarmUI-Style AuxPane Sidecar & Standalone Web Console:** Browse 107k+ skills, inspect raw Markdown vs. Telegraph diffs, dry-run router queries, audit static plugin footprint, and track byte savings visually inside Antigravity's Sidecar Pane or on `http://127.0.0.1:8765`.

---

## Verified Benchmark Results (`gemini-4-hydrogen-tiered-high`)

Reproducible offline harness + `agentapi` telemetry recorded after final router fixes on identical read-only `Dockerfile` + `@vercel/flags/next` audit fixtures ([`benchmarks/fixture/`](./benchmarks/fixture/)):

| Configuration | Turns | Idle Overhead (`sys_chars`) | Total Input Tokens | Delta vs. Baseline |
|---|---:|---:|---:|---|
| Legacy MCP Router + `AGENTS.md` (`Exp B`) | 5 | Non-zero (MCP schemas + rules) | **213,722** | `+87.7%` vs Control A |
| `Control A` (23 Plugins ON, ZIPS OFF) | 3 | Static plugin prompt footprint | **113,886** | — |
| Normal Baseline (`N1`: 0 Plugins, ZIPS OFF) | 5 | `0 (0)` | **95,494** | — |
| **ZIPS v2 + 23 Plugins ON** (`PROOF_Z2_PLUGINS_ON`) | **2** | `0` extra skill tax | **63,052** | **-44.6%** vs Control A |
| **ZIPS v2 Pure — 0 Static Plugins** (`PROOF_Z1_AB`) | **2** | **`0 (0)` verified** | **31,019** | **-67.5%** vs Normal (`N1`) |

Full audit tables, raw run IDs, `PROOF_Z0_IDLE` / `PROOF_Z0_TRAP` gate checks, and reproduction commands live in [`docs/BENCHMARKS.md`](./docs/BENCHMARKS.md) and [`docs/CASE_STUDY.md`](./docs/CASE_STUDY.md).

---

## Quick Installation

### 1. Antigravity IDE (Plugin + SwarmUI-Style AuxPane Sidecar)
```bash
git clone https://github.com/arsh1501a-cpu/skill-vault.git
cd skill-vault
python install.py --target antigravity --fetch-remote
```
- Installs globally under your local profile (`~/.gemini/config/plugins/skill-vault`) across all projects and account switches on the same machine.
- Open the Sidecar Console anytime inside Antigravity via **`sidecar://skill-vault/zips_ui/`** or click its toolbar panel when enabled.

### 2. Gemini CLI Extension
```bash
git clone https://github.com/arsh1501a-cpu/skill-vault.git
cd skill-vault
python install.py --target gemini-cli --fetch-remote
```
- Generates `~/.gemini/extensions/skill-vault/gemini-extension.json` cleanly alongside the `PreInvocation` router.
- Use `--target all` to install for both Antigravity IDE and Gemini CLI simultaneously, or `--uninstall` to cleanly remove both targets.

### 3. Standalone CLI & Loopback Dashboard
```bash
pip install -e .
skill-vault refresh --remote
skill-vault ui --port 8765
```

---

## CLI Command Reference

```text
skill-vault refresh [--remote]               Index local/builtin skills (+ optional HTTPS remote catalog)
skill-vault search <query> [--limit 8]       Search indexed skills via SQLite FTS5 BM25
skill-vault distill <skill_id> [--max-chars 500]  Compile a skill into a Symbolic Telegraph capsule
skill-vault route "<prompt>" [--cwd .]       Simulate PreInvocation routing without touching LLM tokens
skill-vault audit-plugins                    Measure static Turn-1 byte overhead across installed plugins
skill-vault offload-pure --backup <file>     Reversibly mark pure-knowledge plugins dormant in config.json
skill-vault restore-plugins --backup <file>  Restore config.json verbatim from backup
skill-vault ui [--port 8765]                 Launch local loopback Sidecar Console (127.0.0.1)
```

---

## Project Showcase Website (`docs/`)

Open [`docs/index.html`](./docs/index.html) locally or serve `docs/` cleanly via GitHub Pages for an interactive install selector, ZIPS pipeline trace, benchmark chart, and honest security overview (zero third-party JS/CDN dependencies, strict CSP-friendly DOM APIs).

---

## Repository Structure

```text
skill-vault/
├── assets/logo.svg               # 128x128 monochrome crisp vector badge
├── benchmarks/                   # Reproducible micro-bench & Dockerfile/Flags audit fixtures
├── docs/                         # Showcase website + BENCHMARKS.md & CASE_STUDY.md
├── scripts/                      # ZIPS v2 core: PreInvocation hook, FTS5 router, Telegraph compiler, AST scanner
├── sidecars/zips_ui/             # SwarmUI-style AuxPane Sidecar + 127.0.0.1 fallback server
├── tests/                        # Python unittest suite (13 tests) & Node UI/CSP contract tests
├── install.py                    # Cross-platform installer (Antigravity / Gemini CLI / --uninstall)
├── plugin.json                   # Antigravity plugin manifest
├── hooks.json                    # PreInvocation hook template
├── NOTICE.md                     # Clean-room compliance & MIT upstream catalog notices
└── SECURITY.md                   # Defense-in-depth safeguards & vulnerability reporting
```

---

## Clean-Room License & Attribution

- **License:** [MIT License](./LICENSE) (free for personal, academic, and commercial use).
- **Clean-Room Guarantee:** 100% original implementation. Zero code, prompts, or binaries copied from GPLv3 repositories (specifically checked against `tinyhumansai/openhuman` to avoid copyleft license conflicts) or local personal configuration directories.
- **Upstream Public Indexes (Runtime HTTPS Only):** Queries MIT-licensed ecosystems ([Nous Research Hermes Agent Skills](https://hermes-agent.nousresearch.com/docs/api/skills.json), [ClawHub](https://clawhub.ai), and [skills.sh](https://skills.sh)) dynamically when `--fetch-remote` is requested.
- **Contributors ([`AUTHORS.md`](./AUTHORS.md)):** `arsh1501a-cpu` & `Antigravity (Google DeepMind)`.
