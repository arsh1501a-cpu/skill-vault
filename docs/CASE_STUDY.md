# Engineering Case Study: Zero-Idle Predictive Skill Distillation (ZIPS v2)

## 1. The Scaling Paradox of Agent Skill Ecosystems

Modern coding agent ecosystems publish tens of thousands of reusable skills (`SKILL.md` handbooks, framework migration checklists, security auditors, and platform SDK guides). Trying to give an agent access to `107,508+` skills exposes a three-way tension:

1. **Static Prompt Injection:** Injecting `SKILL.md` summaries upfront taxes *every single turn*, even trivial factual questions (`"What does HTTP 429 mean?"`). Across 23 installed plugins alone, static Turn-1 context overhead added `~15.9k` tokens per turn (`Control A`: `113,886` input tokens over 3 turns).
2. **Naive MCP Router Tools (`Exp B`):** Wrapping a skill catalog behind `search_skills` and `load_skill` MCP tools avoids full prose upfront, *but* injects persistent MCP schemas into every prompt and forces the LLM to burn inference turns searching, guessing queries, loading multi-kilobyte guides, and re-reading cached prefix context (`213,722` input tokens across 5 turns — `+87.7%` **worse** than keeping plugins static).
3. **Unassisted Discovery (`N1`):** Without skills, the agent still burns turns and web search calls trying to rediscover current framework conventions (`4 search_web` + `1 search_marketplace` calls = `95,494` total input tokens across 5 turns).

## 2. Decomposing the Token Waterfall

Empirical instrumentation revealed three distinct token buckets inside an IDE coding agent session (`gemini-4-hydrogen-tiered-high` test harness):

```text
Total Session Tokens = [1. Host Core Floor] + [2. Static Plugins] + [3. Dynamic Discovery & Prose]
                           ~14,555 tokens      ~15,908 tokens        up to 180,000+ tokens
                           (immutable by       (eliminated when      (targeted directly by
                            plugins)            pure-knowledge        ZIPS v2 PreInvocation
                                                plugins live in       + Telegraph Compiler)
                                                Skill Vault)
```

Skill Vault (`ZIPS v2`) targets **Bucket 2** (by letting pure-knowledge manuals remain dormant in SQLite until needed) and **Bucket 3** (by moving discovery *out* of inference turns completely).

---

## 3. How ZIPS v2 Works

### 3.1 Pre-Inference Deterministic `PreInvocation` Hook
Instead of registering MCP tools (`<mcp_servers>`) or emitting static `AGENTS.md` guidance, `install.py` wires `scripts/pre_invoke_hook.py` directly into the host's `PreInvocation` lifecycle (`hooks.json`):

- **0 MCP Tool Schemas:** Zero extra schema tokens are sent to the model on Turn 1 or any idle turn.
- **0 Idle Overhead:** When a prompt contains no domain, workspace, or trigger matches (`N0 = 14,555`, `PROOF_Z0_IDLE = 14,563`, `PROOF_Z0_TRAP = 14,567`), the hook returns `{}` in milliseconds, adding **zero** characters (`sys=0`, `sys_chars=0`).
- **Conversation Deduplication:** Already-injected skills per `conversationId` are cached locally so multi-turn follow-ups do not repeatedly inject the same capsule.

### 3.2 Decomposed Multi-Channel Signal Router (`scripts/trigger_index.py`)
Human coding prompts often combine unrelated tasks (e.g., *"Audit Dockerfile and review flags.ts"*). A single naive search query gets overwhelmed by whichever keyword appears first or scores highest on noisy body prose. ZIPS decomposes each prompt across specialized pre-inference channels:

1. **Secret-Safe File Peeker:** Inspects workspace filenames mentioned in the prompt to extract dependency/import tokens (such as `@vercel/flags/next` inside `flags.ts`). Strictly skips secret paths (`.env`, `.env.*`, `*secret*`, `*credential*`, `id_rsa*`, `id_ed25519*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.keystore`) and reads at most `2,048` bytes locally without dumping user code into prompts.
2. **FTS5 (`skills_fts`) + Frontmatter Trigger Signals:** Matches structured triggers (file extensions, import patterns, framework nouns) plus strict multi-term queries across indexed skills.
3. **False-Trigger Defense Guards:**
   - Expanded `_STOPWORDS` rejects high-frequency English glue words (`now`, `yes`, `fix`, `work`, `help`, `please`, etc.).
   - `_is_script_compatible()` prevents >15% non-ASCII skills (e.g., CJK guides) from falsely matching >=85% ASCII prompts.
   - `prompt-fts` fallback enforces `< 28` non-stopword tokens and `require_and=True` so conversational requests cannot match stray words across `107,508+` skills.
4. **Automatic Future-Plugin Sync (`< 0.5 ms`):** `plugins_stamp.json` compares plugin directory modification timestamps so newly installed local plugins are indexed automatically without manual rebuilds.

### 3.3 Symbolic Telegraph Compiler v6 (`scripts/distiller.py`)
Once a domain skill is selected, loading raw `10 KB – 26 KB` Markdown tutorials wastes tokens on boilerplate setup instructions. `distill_skill()` compiles the source document into a **`<= 500 B` Symbolic Telegraph Capsule** preserving high-signal invariants:
- Security audit tables and CWE identifiers (`DF001[C,250]:Running as root; ... DF010[C,312]:Secret ARG default`)
- Breaking renames and prohibited APIs (`` `dedupe` !in Pages Router; `flags` (<- `@vercel/flags`) ``)
- Deontic rules (`MUST`, `NEVER`, `AVOID`) and canonical imports

On benchmark fixtures, this compressed `phy-dockerfile-audit` by **20.2x** (`9,474 B -> 469 B`) and `flags-sdk` by **52.2x** (`25,845 B -> 495 B`), dropping the end-to-end 2-task audit from `95,494` input tokens across 5 turns (`N1`) to `31,019` tokens across 2 turns (`PROOF_Z1_AB`, **-67.5%**), and from `113,886` (`Control A` with 23 active plugins) to `63,052` (`PROOF_Z2_PLUGINS_ON`, **-44.6%**).

### 3.4 Defense-in-Depth Security & Privacy
- **SSRF Protection (`scripts/catalog_url.py`):** Restricts direct HTTPS requests strictly to `ALLOWED_HOSTS` (`raw.githubusercontent.com`, `clawhub.ai`, `api.github.com`, `hermes-agent.nousresearch.com`), parses `github.com` / `skills.sh` metadata URLs offline into raw GitHub URLs, and blocks private/loopback IPs and non-HTTPS schemes.
- **Local-First Trust Boundary (`trust.json`):** Remote auto-injection is OFF by default (`allow_remote_inject: false`); only local skills and user-approved/natively installed skills inject during `PreInvocation`.
- **Python AST + Static Preflight (`scripts/scanner.py`):** Parses fenced Python blocks and bundled `.py` scripts via stdlib `ast` (`eval`/`exec`/`shell=True`/unsafe deserialization) plus shell/Base64/HTML-comment/Unicode checks before caching. Preflight filter only — not a sandbox or runtime malware guarantee.
- **SwarmUI-Style AuxPane Sidecar (`sidecars/zips_ui/`):** Runs on loopback `127.0.0.1` only, validates strict Content Security Policy headers, avoids raw HTML string injection (`textContent` / safe DOM builders), and tracks byte-savings telemetry without storing prompt text.

---

## 4. Real-World Bugs Encountered & Resolved During Development

Building against real production hosts surfaced four concrete failure modes that were fixed and covered by unit/integration tests:

1. **Windows `cp1252` Hook Crash:** Telemetry writes using default Windows codepage threw `UnicodeEncodeError` on non-ASCII skill titles -> fixed by writing UTF-8 JSON telemetry with `ensure_ascii=True`.
2. **Conversational False Positives (`[now-practice]`, `[yes-md-ja]`):** Prompts beginning with *"Yes fix errors..."* or containing *"now"* initially matched CJK or generic skills in the `107k` remote index -> eliminated via expanded `_STOPWORDS`, `_is_script_compatible()`, and strict `require_and=True` fallback gating (`PROOF_Z0_TRAP`: `0` injected skills).
3. **Locked Sidecar Upgrade Failure (`[WinError 32]`):** Upgrading the plugin while Antigravity held a CWD lock on `sidecars/zips_ui` caused `shutil.rmtree` to fail on Windows -> resolved cleanly using `shutil.copytree(..., dirs_exist_ok=True)` and pinning `SKILL_VAULT_PYTHON` in the installed `sidecar.json`.
4. **Sidecar SDK API Arity Mismatch:** Antigravity's `SidecarApp.api(route, handler, 'GET')` invokes `handler(data)` with a single parsed query dict rather than `(body, url)` -> fixed in `sidecars/zips_ui/server.mjs` and locked down with automated contract tests in `tests/ui.test.mjs`.

---

## 5. Honest Limitations & Disclaimers

- **Deterministic Routing Is Probabilistic-Free, Not Omniscient:** Prompts phrased without explicit filenames, ecosystem imports, or standard terminology may receive `{}` (requiring normal model reasoning or web/manual lookup), while rare phrasing could match an unwanted skill.
- **Lossy Telegraph Mode vs. Adaptive Lossless Mode:** Compressing a 25 KB manual down to `<= 500 B` intentionally omits verbose prose examples (use default **`adaptive` lossless mode** or `mode=full` whenever procedural steps or `scripts/` matter, and consult upstream docs for critical deployments).
- **Host Floor Cannot Be Zeroed:** Every IDE/CLI host injects its own system prompt and core toolset (~`14.5k` tokens in our test environment). `Skill Vault` achieves `0` *additional* idle skill/router overhead, not `0` total conversation tokens.
- **Clean-Room Boundaries:** `Skill Vault` is an independent clean-room MIT project. No code from `tinyhumansai/openhuman` (GPLv3) or proprietary IDE bundles is included. Remote catalog skills remain subject to their upstream authors' licenses.
