<div align="center">
  <img src="./assets/logo.svg" alt="Skill Vault Logo" width="84" height="84" />
  <h1>Skill Vault (ZIPS v2)</h1>
  <p><strong>107,508+ Agent Skills. Zero Idle Tokens.</strong></p>
  <p>Zero-Idle Predictive Skill Router, Symbolic Telegraph Compiler, AST Security Scanner &amp; SwarmUI-Style AuxPane Console for Antigravity and Gemini CLI.</p>
  <p>
    <a href="https://github.com/arsh1501a-cpu/skill-vault/actions/workflows/ci.yml"><img src="https://github.com/arsh1501a-cpu/skill-vault/actions/workflows/ci.yml/badge.svg" alt="Cross-OS CI" /></a>
    <a href="https://codespaces.new/arsh1501a-cpu/skill-vault"><img src="https://github.com/codespaces/badge.svg" alt="Open in GitHub Codespaces" /></a>
  </p>
  <p>
    <a href="https://arsh1501a-cpu.github.io/skill-vault/"><strong>Live Site &amp; Video Demo</strong></a> ·
    <a href="./docs/BENCHMARKS.md">Empirical Benchmarks</a> ·
    <a href="./docs/CASE_STUDY.md">Engineering Case Study</a> ·
    <a href="https://github.com/arsh1501a-cpu/skill-vault/discussions">Discussions</a> ·
    <a href="https://github.com/arsh1501a-cpu/skill-vault/issues/new?template=tester-review.yml">Tester Review Form</a> ·
    <a href="./SECURITY.md">Security Policy</a> ·
    <a href="./LICENSE">MIT License</a>
  </p>
</div>

<div align="center">
  <a href="https://arsh1501a-cpu.github.io/skill-vault/#demo">
    <img src="./docs/demo-preview.gif" alt="Skill Vault (ZIPS v2) Product Walkthrough — CLI PreInvocation trace, 107k+ catalog diff, Router Lab idle check, Telemetry, Plugin Audit & Empirical Benchmarks" width="820" />
  </a>
  <br />
  <sub>
    <strong>34s Product Walkthrough:</strong>
    <a href="https://arsh1501a-cpu.github.io/skill-vault/#demo">Watch Full HD MP4 on Website</a> ·
    <a href="https://github.com/arsh1501a-cpu/skill-vault/releases/tag/v1.0.0">Release v1.0.0 Asset</a> ·
    <a href="https://arsh1501a-cpu.github.io/skill-vault/llms-full.txt">LLM Reference (<code>llms-full.txt</code>)</a>
  </sub>
</div>

---

> **Important Disclaimer:** Deterministic pre-inference routing and `<= 500 B` Telegraph compression are heuristics designed for speed and token efficiency — they **can miss implicit requirements or omit edge-case nuances** present in full documentation. Always verify security-critical, production, or destructive actions against primary upstream sources. Provided "AS IS" under the [MIT License](./LICENSE).

---

## Why Skill Vault? (Solving Agent Context Bloat & the MCP Router Paradox)

Giving AI coding agents access to thousands of domain manuals (`SKILL.md`) usually forces a painful trade-off:
- **Static Plugin Loading** taxes every turn upfront (`~15.9k` extra Turn-1 tokens across `23` installed plugins).
- **Naive MCP Tool Routers (`Exp B`)** make efficiency **worse** (+87.7% total tokens: `213,722` vs. `113,886`) by injecting persistent tool schemas into `<mcp_servers>` and forcing extra discovery/load inference turns.

**Skill Vault (`ZIPS v2`)** moves skill discovery **out of inference completely**:

1. **Zero MCP Schema Tax (`PreInvocation` Hook):** Adds **0** tools to `<mcp_servers>` and **0** static lines to `AGENTS.md`. Ordinary chat or factual prompts receive `{}` with **0 injected skill tokens**.
2. **Multi-Channel Workspace & Import Peeker:** Safely inspects workspace signals and non-secret file imports (explicitly skipping `.env`, `*secret*`, `*credential*`, SSH keys, and certificates) before Turn 1 starts.
3. **Symbolic Telegraph Compiler (`<= 500 B`):** Distills verbose `10 KB – 26 KB` `SKILL.md` guides by **20x–52x** into compact invariants (`CWE` audit rules, breaking import renames, deontic constraints).
4. **Defense-in-Depth Security:** Blocks SSRF via strict HTTPS origin allowlists (`scripts/catalog_url.py`) and scans remote skills statically for `curl | bash`, obfuscation, or hidden prompt injections before caching (`scripts/scanner.py`).
5. **SwarmUI-Style AuxPane Sidecar & Standalone Web Console:** Browse `107,508+` skills, inspect raw Markdown vs. Telegraph diffs, dry-run router queries, audit static plugin footprint descending by char count, and track byte savings visually inside Antigravity's Sidecar Pane or on `http://127.0.0.1:8765`.

---

## Verified Benchmark Results (`gemini-4-hydrogen-tiered-high` / `--model=flash`)

Reproducible offline harness + `agentapi` telemetry recorded after final router fixes on identical read-only `Dockerfile` + `@vercel/flags/next` audit fixtures ([`benchmarks/fixture/`](./benchmarks/fixture/)):

| Architecture / Configuration | Turns | Idle Skill Overhead (`sys_chars`) | Total Input Tokens | Delta vs. Baseline |
|---|---:|---:|---:|---|
| Legacy MCP Router + `AGENTS.md` (`Exp B`, 23 Plugins) | 5 | Non-zero (MCP schemas + rules) | **213,722** | `+87.7%` vs `Control A` |
| `Control A` (23 Plugins ON, ZIPS OFF) | 3 | Static plugin prompt footprint | **113,886** | — |
| Normal Baseline (`N1`: 0 Plugins, ZIPS OFF) | 5 | `0 (0)` | **95,494** | — |
| **ZIPS v2 + 23 Plugins ON** (`PROOF_Z2_PLUGINS_ON`) | **2** | `0` extra skill tax | **63,052** | **-44.6%** vs `Control A` / **-70.5%** vs `Exp B` |
| **ZIPS v2 Pure — 0 Static Plugins** (`PROOF_Z1_AB`) | **2** | **`0 (0)` verified** | **31,019** | **-67.5%** vs `Normal (N1)` |

Full audit tables, raw run IDs (`40e841d6`, `7a9bee52`, `4c32778b`, `03b73d9d`, `a0fbc88f`, `c845568c`, `6a3a8acb`, `486637ae`), and reproduction steps live in [`docs/BENCHMARKS.md`](./docs/BENCHMARKS.md) and [`docs/CASE_STUDY.md`](./docs/CASE_STUDY.md).

---

## Try It Safely in 15 Seconds (Zero IDE Changes)

Want to verify whether Skill Vault works before modifying anything in `~/.gemini`? Run it read-only or inside a free cloud browser sandbox:

1. **Free Cloud Browser Sandbox (GitHub Codespaces):** Click [**Open in GitHub Codespaces**](https://codespaces.new/arsh1501a-cpu/skill-vault) (uses your free monthly GitHub quota; auto-installs in a clean container and forwards port `8765` for `skill-vault ui`).
2. **Read-Only Local Dry Run (Zero IDE/Config Edits — optional `--remote` indexes public MIT skills into a disposable `SKILL_VAULT_HOME` folder):**
```bash
git clone https://github.com/arsh1501a-cpu/skill-vault.git && cd skill-vault
python -B benchmarks/run_benchmark.py
SKILL_VAULT_HOME=.tmp-vault python -B -m scripts.vault_cli refresh --remote
SKILL_VAULT_HOME=.tmp-vault python -B -m scripts.vault_cli route "Explain what HTTP 429 means" --cwd benchmarks/fixture
SKILL_VAULT_HOME=.tmp-vault python -B -m scripts.vault_cli route "Audit Dockerfile for security issues" --cwd benchmarks/fixture
```
3. **Share Independent Results:** Found a false trigger, miss, or win? Post an unfiltered [**Tester Review**](https://github.com/arsh1501a-cpu/skill-vault/issues/new?template=tester-review.yml) or join [**GitHub Discussions**](https://github.com/arsh1501a-cpu/skill-vault/discussions).

---

## Quick Installation

### 0. Non-Tech 1-Click Installer (No Terminal Needed)
1. Click **Code -> Download ZIP** (or clone this repo) and unzip it anywhere.
2. Double-click **`install-windows.bat`** (Windows) or **`install-mac-linux.command`** (macOS / Linux).
3. It installs Skill Vault into Antigravity IDE, downloads the `107k+` public + local skill directory (falling back to local-only if offline), and launches the **Skill Directory UI** at `http://127.0.0.1:8765`.
4. Reload Antigravity IDE (or close and reopen the `Skill Vault` sidecar tab) to see the built-in IDE panel.

#### Download & Disk Size Breakdown

| What | Typical Size | Notes |
|---|---:|---|
| **GitHub Download (`ZIP` / `git clone`)** | **~5.2 MB** | `~240 KB` code, UI & installers + `~4.9 MB` `docs/` preview GIF & walkthrough video |
| **Installed Antigravity Plugin** | **~0.4 MB** | Copied to `~/.gemini/config/plugins/skill-vault` (zero media bloat) |
| **Optional `--fetch-remote` Local Catalog** | **~142 MB** | Local SQLite FTS5 index + catalog JSON (`107,508+` searchable skills in `~/.gemini/config/skill-vault`) |

### 1. Antigravity IDE (Plugin + SwarmUI-Style AuxPane Sidecar)
```bash
git clone https://github.com/arsh1501a-cpu/skill-vault.git
cd skill-vault
python install.py --target antigravity --fetch-remote
```
- Installs globally under your local profile (`~/.gemini/config/plugins/skill-vault`) across all projects and account switches on the same machine, and auto-indexes future installed plugins via `plugins_stamp.json`.
- Reload Antigravity IDE to expose the native AuxPane Sidecar view, or launch standalone immediately via `skill-vault ui --port 8765`.

### 2. Gemini CLI Extension
```bash
git clone https://github.com/arsh1501a-cpu/skill-vault.git
cd skill-vault
python install.py --target gemini-cli --fetch-remote
```
- Generates `~/.gemini/extensions/skill-vault/gemini-extension.json` alongside the `PreInvocation` hook router.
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
skill-vault refresh [--remote]                    Index local/builtin skills (+ optional HTTPS remote catalog)
skill-vault search <query> [--limit 8]            Search indexed skills via SQLite FTS5 BM25
skill-vault distill <skill_id> [--max-chars 500]  Compile a skill into a Symbolic Telegraph capsule
skill-vault route "<prompt>" [--cwd .]            Simulate PreInvocation routing without touching LLM tokens
skill-vault audit-plugins                         Measure static Turn-1 byte overhead across installed plugins
skill-vault offload-pure --backup <file>          Reversibly mark pure-knowledge plugins dormant in config.json
skill-vault restore-plugins --backup <file>       Restore config.json verbatim from backup
skill-vault ui [--port 8765]                      Launch local loopback Sidecar Console (127.0.0.1)
```

---

## Frequently Asked Questions (FAQ)

<details>
<summary><strong>Does Skill Vault make every message consume 0 total tokens?</strong></summary>

No — **0 idle skill/router overhead** means Skill Vault injects `0` skill bytes on conversational or factual queries (`PROOF_Z0_IDLE`: `sys=0`, `sys_chars=0`). Your IDE host runtime still sends its own built-in core system prompt and base tools (`~14.5k` tokens in our test runtime), which plugins cannot eliminate.
</details>

<details>
<summary><strong>Is this tied to one GitHub/Google account, or local across all projects?</strong></summary>

It installs locally under `~/.gemini/config/plugins/skill-vault` on your OS profile, persists across account switches on the same machine, runs globally across every project/chat on that machine, and detects future newly installed plugins automatically via directory mtimes.
</details>

<details>
<summary><strong>Does Skill Vault include code from GPLv3 repositories or private local configs?</strong></summary>

No. Skill Vault is a 100% clean-room MIT project checked specifically against `tinyhumansai/openhuman` (GPLv3). No scraped corpora, local SQLite databases, or secrets are committed; remote catalogs (`NousResearch/hermes-agent`, `ClawHub`, `skills.sh`) are queried dynamically over HTTPS only when you pass `--fetch-remote`.
</details>

---

## Repository Structure

```text
skill-vault/
├── assets/logo.svg               # 128x128 monochrome crisp vector badge
├── benchmarks/                   # Reproducible micro-bench & Dockerfile/Flags audit fixtures
├── docs/
│   ├── index.html                # Showcase site (Schema.org JSON-LD, Open Graph, interactive chart, <video>)
│   ├── demo-walkthrough.mp4      # 34s H.264 720p product walkthrough demo
│   ├── demo-preview.gif          # Auto-playing README preview animation
│   ├── og-card.png               # 1200x630 social preview card (GitHub/X/LinkedIn/Search)
│   ├── llms.txt / llms-full.txt  # Generative Engine Optimization (GEO) indexes for AI bots
│   ├── robots.txt / sitemap.xml  # Search + AI crawler indexing rules & video sitemap
│   ├── BENCHMARKS.md             # Raw empirical benchmark proofs & offline reproduction steps
│   ├── CASE_STUDY.md             # Engineering deep-dive, waterfall breakdown, and resolved bugs
│   └── OUTREACH_PLAN.md          # Rule-checked HN, Reddit, Newsletter & Creator outreach playbook
├── scripts/                      # ZIPS v2 core: PreInvocation hook, FTS5 router, Telegraph compiler, AST scanner
├── sidecars/zips_ui/             # SwarmUI-style AuxPane Sidecar + 127.0.0.1 fallback server
├── tests/                        # Python unittest suite (13 tests) & Node UI/CSP contract tests (3 tests)
├── CITATION.cff                  # GitHub native academic/software citation metadata
├── install-windows.bat           # 1-click Windows installer (no terminal needed)
├── install-mac-linux.command     # 1-click macOS/Linux installer
├── install.py                    # Cross-platform installer (Antigravity / Gemini CLI / --uninstall)
├── plugin.json                   # Antigravity plugin manifest
├── hooks.json                    # PreInvocation hook template
├── NOTICE.md                     # Clean-room compliance & MIT upstream catalog notices
└── SECURITY.md                   # Defense-in-depth safeguards & disclaimers
```

---

## Clean-Room License, Citation & Attribution

- **License:** [MIT License](./LICENSE) (free for personal, academic, and commercial use).
- **Citation:** Metadata provided in [`CITATION.cff`](./CITATION.cff).
- **Upstream Public Indexes (Runtime HTTPS Only):** Queries MIT-licensed ecosystems ([Nous Research Hermes Agent Skills](https://hermes-agent.nousresearch.com/docs/api/skills.json), [ClawHub](https://clawhub.ai), and [skills.sh](https://skills.sh)) dynamically when `--fetch-remote` is requested.
- **Contributors ([`AUTHORS.md`](./AUTHORS.md)):** `arsh1501a-cpu` & `Antigravity (Google DeepMind)`.
