<div align="center">
  <img src="./assets/logo.svg" alt="Skill Vault Logo" width="84" height="84" />
  <h1>Skill Vault (ZIPS v2)</h1>
  <p><strong>Local-First Skill Router &amp; 107k+ Native Directory. Zero Idle Tokens.</strong></p>
  <p>Zero-Idle PreInvocation Router, Adaptive Lossless <code>SKILL.md</code> / Telegraph Injector, Python AST + Static Preflight Screen &amp; SwarmUI-Style AuxPane Directory for Antigravity and Gemini CLI.</p>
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

> **Important Disclaimer:** Deterministic pre-inference routing is a heuristic, compact `capsule` mode (`<= 500 B`) is intentionally lossy (default **`adaptive` mode** injects lossless full `SKILL.md` for procedural/script skills), the Python AST + static preflight check (`scripts/scanner.py`) is **not** a runtime sandbox or malware guarantee, and remote auto-injection is **OFF by default** until you review & approve/install a skill. Provided "AS IS" under the [MIT License](./LICENSE).

---

## When Should You Use Skill Vault? (Honest Fit)

- **If 5–15 small native skills work for you:** Antigravity's built-in `.agents/skills/` or `~/.gemini/config/skills/` loader already handles progressive disclosure cleanly — you do not need Skill Vault.
- **When Skill Vault helps:** (1) Keeping heavy third-party plugin suites (`23` plugins = `~15.9k` Turn-1 tokens) out of casual turns (`0` idle tokens), (2) searching/filtering `107,508+` catalog entries offline (clearly tagged `Installed`, `Direct SKILL.md`, or `Metadata Only`) + scanning them locally before running `skill-vault install-skill <id>`, and (3) bundling offline `skills/` (`docker-security-audit` with helper scripts & CWE checklist, `python-api-resilience`, `git-release-hygiene`) in `~/.gemini/config/skill-vault/custom/` with zero Turn-1 bloat.

---

## Architecture Highlights (Local-First Safety & Adaptive Fidelity)

1. **Zero MCP Schema Tax (`PreInvocation` Hook):** Adds **0** tools to `<mcp_servers>` and **0** static lines to `AGENTS.md`. Ordinary chat receives `{}` (`0` injected tokens), and per-conversation state hashes prevent repeated tool-loop injections.
2. **Local-First Trust Boundary (`allow_remote_inject: false` Default):** Unapproved internet Markdown is **never** silently fetched or injected into `PreInvocation` context by default — only local skills and skills you explicitly inspected and approved/installed natively route automatically (opt into dynamic remote injection explicitly with `--allow-remote-inject`).
3. **Adaptive Lossless Full Mode + Telegraph Compaction:** Multi-step procedural skills with numbered steps, `scripts/`, or `references/` inject the **lossless full `SKILL.md` body** plus `SCRIPTS:`/`REFERENCES:` file paths by default (`--mode adaptive`); huge reference docs without scripts compact into `<= 500 B` Telegraph capsules alongside a `FULL_SKILL_PATH` pointer.
4. **Python AST + Static Preflight & SSRF Guards:** Directly connects only to `ALLOWED_HOSTS` (`raw.githubusercontent.com`, `clawhub.ai`, `api.github.com`, `hermes-agent.nousresearch.com`; rewrites `github.com`/`skills.sh` URLs locally without scraping HTML). Before caching or native install, `scripts/scanner.py` parses fenced Python blocks and `.py` scripts via stdlib `ast` (`eval`/`exec`/`shell=True`/unsafe deserialization/network+secret exfil) plus shell/Base64/HTML-comment/Unicode rules.
5. **SwarmUI-Style AuxPane Sidecar & Standalone Web Console:** Browse `107,508+` entries tagged clearly as `Installed`, `Direct SKILL.md`, or `Metadata Only`, inspect raw Markdown vs. capsules, copy 1-click native install commands, dry-run router queries, and inspect Turn-1 plugin footprint on `http://127.0.0.1:8765` or inside Antigravity.

---

## Self-Conducted 2-Task Ablation Benchmark (`gemini-4-hydrogen-tiered-high` / `--model=flash`)

Reproducible offline harness + `agentapi` telemetry recorded by the project on `benchmarks/fixture/` (`Dockerfile` + `@vercel/flags/next`). Note: this is a self-conducted 2-task ablation (baseline `N1` spent 4 web searches while ZIPS pre-routed guidance), not an independent multi-task quality benchmark — see [`docs/BENCHMARKS.md`](./docs/BENCHMARKS.md):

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
| **Optional `--fetch-remote` Local Catalog** | **~142 MB** | Local SQLite FTS5 index + catalog JSON (`107,508+` searchable metadata + direct entries in `~/.gemini/config/skill-vault`; remote auto-inject stays OFF by default) |

### 1. Antigravity IDE (Plugin + SwarmUI-Style AuxPane Sidecar)
```bash
git clone https://github.com/arsh1501a-cpu/skill-vault.git
cd skill-vault
python install.py --target antigravity --fetch-remote
```
- Installs globally under your local profile (`~/.gemini/config/plugins/skill-vault`), copies bundled `skills/` into local ZIPS storage (`0` static Turn-1 cost; pass `--native-starter-skills` to also register them directly in `~/.gemini/config/skills/` for `/<name>`), and indexes future plugins automatically via `plugins_stamp.json`.
- Use `--uninstall` to completely remove the plugin, Gemini CLI extension, SQLite database, and telemetry (pass `--uninstall --keep-data` if you want to retain the local index).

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
skill-vault refresh [--remote]                    Index local/builtin skills (+ optional HTTPS discovery catalog)
skill-vault search <query> [--limit 8]            Search indexed skills via SQLite FTS5 BM25
skill-vault install-skill <id> [--scope user|project]  Preflight-scan & install skill natively (~/.gemini/config/skills or .agents/skills)
skill-vault install-starter                       Install bundled MIT starter skills into ZIPS custom storage
skill-vault approve <skill_id>                    Preflight-scan & approve one remote skill for PreInvocation routing
skill-vault trust [--allow-remote | --local-only] [--mode adaptive|capsule|full]
skill-vault distill <skill_id> [--max-chars 500]  Compile a skill into a compact Symbolic Telegraph capsule
skill-vault route "<prompt>" [--cwd .] [--mode adaptive|capsule|full] [--allow-remote]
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
│   ├── BENCHMARKS.md             # Self-conducted benchmark logs & offline reproduction steps
│   └── CASE_STUDY.md             # Engineering deep-dive, waterfall breakdown, and resolved bugs
├── skills/                       # Bundled MIT starter skills (`docker-security-audit` + scripts/ + references/, API resilience, git hygiene)
├── scripts/                      # ZIPS v2 core: PreInvocation hook, FTS5 router, adaptive injector, Python AST preflight
├── sidecars/zips_ui/             # SwarmUI-style AuxPane Sidecar + 127.0.0.1 fallback server
├── tests/                        # Python unittest suite & Node UI/CSP contract tests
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
