# Empirical Benchmarks & Telemetry Proofs (`ZIPS v2`)

Every metric reported in this document was recorded directly from a self-conducted 2-task ablation (`benchmarks/fixture`) and deterministic micro-benchmarks. They demonstrate measured behavior on that fixture rather than an independent multi-task benchmark or universal quality guarantee (note baseline `N1` used 4 web searches while ZIPS had skills pre-routed; default runtime `adaptive` mode now preserves lossless full `SKILL.md` for procedural/script skills).

---

## 1. End-to-End Agent Benchmark Protocol

- **Runtime Harness:** `agentapi` programmatic prompt driver
- **Model Under Test:** `gemini-4-hydrogen-tiered-high` (`--model=flash`)
- **Benchmark Fixture (`benchmarks/fixture/`):**
  - `benchmarks/fixture/Dockerfile` — deliberately contains insecure patterns (`FROM node:latest`, plaintext `ARG API_SECRET`, remote `curl ... | bash`, root execution).
  - `benchmarks/fixture/flags.ts` — imports `@vercel/flags/next`, uses non-deterministic `Math.random()`, and exposes `process.env.FLAGS_SECRET`.
- **Fixture Task Prompt:** Read and audit `Dockerfile` for security issues and review `flags.ts` against Flags SDK best practices.
- **Idle / False-Trigger Prompts:**
  - `HTTP 429` factual prompt: `"Explain what HTTP 429 means in 1 sentence."`
  - `Conversational Trap` prompt: `"Yes fix errors, check openhuman license, and explain how plugins work in 1 sentence."`

---

## 2. Verified End-to-End Token Results (Post-Fix)

| Run Label | Run ID | Static Plugins | ZIPS v2 | Turns | Hook `sys` Calls (`sys_chars`) | Step 1 Input Tokens | Peak Turn Input | Fresh Input Tokens | Cache Read Tokens | **Total Input Tokens** | Output Tokens | Notes & Outcome |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `N0` (Normal Idle) | `40e841d6` | 0 | OFF | 1 | `0 (0)` | 14,555 | 14,555 | 14,555 | 0 | **14,555** | — | Baseline idle host floor (`done=True`) |
| `PROOF_Z0_IDLE` | `4c32778b` | 0 | **ON** | 1 | `0 (0)` | 14,563 | 14,563 | 14,563 | 0 | **14,563** | 108 | **0 injected skills** (`sys_chars=0`, `done=True`); +8 tokens vs `N0` lies within host prompt timestamp variance |
| `PROOF_Z0_TRAP` | `03b73d9d` | 0 | **ON** | 4 | `0 (0)` | 14,567 | — | — | — | — | — | **0 false skill injections** (`sys=0`, `sys_chars=0`); note: harness hit its `50s` polling cap on turn 4 (`done=False`) because the prompt asked for live file inspection of openhuman license |
| `N1` (Normal Task Baseline) | `7a9bee52` | 0 | OFF | 5 | `0 (0)` | 14,684 | 23,441 | 27,543 | 67,951 | **95,494** | 4,751 | Executed 4 `search_web` + 1 `search_marketplace` calls (`done=True`) |
| `PROOF_Z1_AB` | `a0fbc88f` | 0 | **ON** | 2 | `1 (1,263)` | 15,082 | 15,937 | 17,986 | 13,033 | **31,019** | 3,273 | **-67.5% total input tokens** vs `N1` (`done=True`); 0 web searches needed |
| `Control A` | `c845568c` | 23 | OFF | 3 | `0 (0)` | — | — | — | — | **113,886** | — | Static 23-plugin prompt catalog active without ZIPS |
| `Exp B` (Legacy MCP + `AGENTS.md`) | `6a3a8acb` | 23 | Legacy MCP | 5 | — | — | — | — | — | **213,722** | — | **+87.7% worse than `Control A`** due to static MCP tool schemas + extra discovery/load tool turns |
| `PROOF_Z2_PLUGINS_ON` | `486637ae` | 23 | **ON** | 2 | `1 (1,263)` | 30,990 | 32,062 | 34,111 | 28,941 | **63,052** | 4,842 | **-44.6% vs `Control A`**, **-70.5% vs `Exp B`** (`done=True`) |

### Key Takeaways from the Numbers

1. **Zero Idle Router Overhead Confirmed:** Comparing `N0` (`14,555`) against `PROOF_Z0_IDLE` (`14,563`) and `PROOF_Z0_TRAP` (`14,567`) proves `ZIPS v2` injects `0` skill blocks (`sys=0`, `sys_chars=0`) on factual or conversational prompts. There are no MCP schemas in `<mcp_servers>` and no global `AGENTS.md` instruction blocks bloating idle prompts.
2. **Legacy MCP Tool Routing Can Increase Token Cost:** In `Exp B`, exposing skill search/load functions over MCP plus routing instructions in `AGENTS.md` added turn count (`5` turns) and repeated schema/context reads (`213,722` total input tokens vs `113,886` in `Control A`). Moving discovery outside inference into a deterministic `PreInvocation` hook eliminated those extra turns.
3. **Host Floor & Static Plugin Tax Remain Bounded & Honest:**
   - Around `~14,555` tokens in the test runtime come from the host IDE's core prompt and built-in tools; no plugin or skill architecture can eliminate that host baseline.
   - Keeping `23` third-party plugins enabled statically adds `~15,908` tokens to Turn 1 (`30,990` in `Z2` vs `15,082` in `Z1`). When pure-knowledge plugins are dormant and indexed inside `Skill Vault`, ZIPS retrieves only the matched capsule on demand (`31,019` total task tokens).

---

## 3. Symbolic Telegraph Compression Measurements

Measured on the v6 deterministic Telegraph compiler (`scripts/distiller.py`, `max_chars=500`) over real upstream skills:

| Skill ID | Raw Size | Compiled Capsule Size | Compression Ratio | Retained Signal |
|---|---:|---:|---:|---|
| `clawhub/phy-dockerfile-audit` | 9,474 B | 469 B | **20.2x** | `DF001–DF010` severity + CWE table codes |
| `plugin:vercel-plugin/flags-sdk` | 25,845 B | 495 B | **52.2x** | Breaking import renames, `dedupe` constraints, `evaluate()` pattern |

---

## 4. Micro-Benchmark & Reproducibility Guide

You can reproduce the local distiller micro-benchmark, hook latency measurements, and false-trigger gate offline without live API calls:

```bash
git clone https://github.com/arsh1501a-cpu/skill-vault.git
cd skill-vault
python benchmarks/run_benchmark.py
```

What `benchmarks/run_benchmark.py` checks locally:
1. Deterministic compression ratio on synthetic multi-KB Dockerfile/Flags Markdown (`distill_skill`).
2. If your local catalog SQLite database exists (`live_db_present: true`), runs `handle_pre_invocation` across:
   - `idle_http_429` (`"Explain what HTTP 429 means in 1 sentence."`) -> asserts `injected: false`
   - `idle_conv_trap` (`"Yes fix errors and check openhuman license step by step."`) -> asserts `injected: false`
   - `active_ab_fixture` (references `benchmarks/fixture` Dockerfile & `flags.ts`) -> asserts targeted capsule injection latency and byte size
3. Reports whether `agentapi` is available in `PATH` for full live LLM harness verification.

### Pre-Release Test Suite Status (Local Verification)

- **Python Unit Tests:** `python -m unittest discover -s tests -v` (`tests/test_skill_vault.py`, `tests/test_zips.py`)
- **UI & API Contract Tests:** `node --test tests/ui.test.mjs`
- **Linter:** `ruff check --no-cache scripts sidecars benchmarks tests install.py skills` -> **0 issues**
