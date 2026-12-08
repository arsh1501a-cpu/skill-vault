# Launch, Influencer, Newsletter & Community Outreach Playbook (`Skill Vault`)

> Honest, rule-compliant launch strategy tailored to `arsh1501a-cpu/skill-vault`. Built around verified submission mechanics, real eligibility checks, and honest fit assessments—no spam blasts or rule-violating growth hacks.

---

## 1. Pre-Launch Checklist (Do Before Any Public Post)

1. **Confirm Video & Links Live:**
   - GitHub Repo: `https://github.com/arsh1501a-cpu/skill-vault`
   - GitHub Pages Site + Live Video Player: `https://arsh1501a-cpu.github.io/skill-vault/`
   - Attach `demo-walkthrough.mp4` (`docs/demo-walkthrough.mp4`) cleanly via GitHub Release `v1.0.0` *and* optionally drag-and-drop `demo-walkthrough.mp4` directly into GitHub's web editor for `README.md` if you also want GitHub's native HTML5 video scrubber (the repo README already auto-plays `demo-preview.gif` natively without any drag-and-drop).
2. **Account Hygiene Check:**
   - Check your **Reddit** account age and comment/post karma before posting (see Section 4).
   - Check your **Hacker News** account history and confirm you can stay online continuously for **3–4 hours** after posting `Show HN` to answer technical questions.
3. **Google Search Console & Bing Webmaster Indexing (Optional, High ROI):**
   - Add `https://arsh1501a-cpu.github.io/skill-vault/` in **Google Search Console** (URL prefix verification via HTML tag or DNS) and submit `https://arsh1501a-cpu.github.io/skill-vault/sitemap.xml` so Google indexes `llms.txt`, `llms-full.txt`, and structured `SoftwareApplication` / `VideoObject` / `FAQPage` schema immediately rather than waiting weeks for passive discovery.
   - Add the same sitemap in **Bing Webmaster Tools** (which feeds ChatGPT Search / Copilot web retrieval directly alongside `OAI-SearchBot`).

---

## 2. Tech Influencer Outreach — Honest Fit Assessment

### A. Should You Pitch Vaibhav Sisinty (`@vaibhavsisinty` / GrowthSchool)?
**Honest Verdict: Conditional (Wait for initial dev traction first, OR re-frame strictly visually).**
- **Why:** Vaibhav Sisinty (`2M+` Instagram followers, GrowthSchool / Outskill founder, newsletter *Staying Ahead*, general contact `hi@growthschool.io` / creator partnerships) focuses heavily on **no-code AI workflows, prompts, marketing automation, and accessible productivity hacks for non-engineering professionals and founders**.
- **Where a cold dev pitch fails:** Sending him `PreInvocation hook` diffs, CWE tables, or SQLite FTS5 internals will be skipped because his audience doesn't configure `.gemini` hooks or MCP servers.
- **When it *IS* a good idea:** Once the repo clears ~50–100+ GitHub stars or a strong Product Hunt/HN signal, pitch a **1-line visual outcome angle**: *"Built a free open-source tool that gives Google Gemini CLI / Antigravity access to 107,000+ AI skills with ZERO idle tokens (-67.5% token bill), plus a visual dashboard — 33s demo attached."* Send as a crisp, respectful DM to `@vaibhavsisinty` or brief pitch to `hi@growthschool.io` / GrowthSchool's editorial partnerships team — never spam daily.

### B. Better Day-1 Creator Fits (Developer / AI Coding Tool Audience)
Target creators who actively cover **CLI coding agents, MCP, context optimization, and open-source developer tooling** (where `-67.5% tokens` and *"why MCP routers increased tokens +87.7%"* is a genuinely viral engineering hook):
- **YouTube / X Dev & AI Builders:** Look for creators regularly reviewing Gemini CLI, Claude Code, Cursor, Windsurf, local AI agents, and MCP optimization on X (`#buildinpublic`, `#AIAgents`, `#MCP`, `#GeminiCLI`) and YouTube dev channels.
- **DM / Email Template for Technical Creators (<= 90 words):**

```text
Subject: Why naive MCP skill routers wasted +87.7% tokens (and a 0-idle-token MIT fix)

Hey [Name],

I benchmarked trying to give Gemini/Antigravity coding agents access to 107,000+ skills:
- Static plugins bloated every turn (~113k tokens)
- Naive MCP search/load tools actually made it +87.7% WORSE (213k tokens across extra turns)

So I built Skill Vault (MIT): a deterministic PreInvocation router + <=500 B Symbolic Telegraph compiler that dropped total task tokens by -67.5% (31k vs 95k) with 0 idle overhead, plus a local dashboard UI.

33s walkthrough + exact transcripts: https://arsh1501a-cpu.github.io/skill-vault/
Repo: https://github.com/arsh1501a-cpu/skill-vault

Thought the "MCP routers can double token bills" finding might make an interesting teardown. Zero ask!

— arsh1501a-cpu
```

---

## 3. Newsletter Outreach (Self-Curated vs. Direct Submission)

You asked whether newsletters hunt repos themselves or accept pitches—both happen, depending on the publication:

| Newsletter | How They Discover Tools | Eligibility & Honest Strategy | Direct Action / Pitch Angle |
|---|---|---|---|
| **Console.dev** | Direct developer pitches + editorial review | Focuses on **open-source dev tools, CLIs, and early/beta infra** with clear install & docs. Strong fit! | Email **`hello@console.dev`** directly with GitHub link, MIT license, 1-command install, and verified benchmark delta. |
| **AlphaSignal** | Automated trend crawler across **GitHub velocity, Hacker News, arXiv, Hugging Face** | They hunt automatically once a repo shows star velocity or hits HN/Reddit top feeds. Also check their site contact/listing form (`alphasignal.ai`). | Publish HN / Reddit / Dev.to first to spark star velocity, then submit via `alphasignal.ai` if desired. |
| **TLDR AI / TLDR Dev** | Human engineer curators + reader tips | High-signal open-source repos, empirical AI engineering benchmarks, framework tools (`tldr.tech`). | Use feedback/contact channels on **`tldr.tech`** linking `docs/CASE_STUDY.md` (lead with the `-67.5%` / `+87.7% MCP paradox` engineering finding). |
| **Ben's Bites** | Curators scout X, Product Hunt, GitHub + paid tool placements | Free editorial inclusion generally requires organic buzz on X / Product Hunt; paid "Tool Placement" available via media kit (`bensbites.com`). | Launch clean 33s demo clip on X + Product Hunt first; tag organic builder communities rather than cold paying on Day 1. |
| **Pointer.io** | Editorial curation for senior/staff engineers | Strong fit for architectural deep dives (`syntackle` / newsletter curator links) focused on solving real workflow pain, zero hype. | Pitch `docs/CASE_STUDY.md` highlighting deterministic pre-inference routing vs. LLM tool loops. |

### Ready-to-Send Pitch for `hello@console.dev`
```text
Subject: Skill Vault (MIT) — Deterministic PreInvocation Skill Router & <=500B Telegraph Compiler

Hi Console team,

Built an open-source (MIT) CLI, Antigravity plugin/sidecar, and Gemini CLI extension called Skill Vault (ZIPS v2).

Problem: Loading agent skills statically wastes ~16k tokens/turn, while exposing search_skills/load_skill MCP tools increased our measured task tokens by +87.7% (213k vs 113k) due to schema bloat and discovery loops.

What Skill Vault does: Routes workspace signals/imports deterministically in a PreInvocation hook (<25ms idle reject -> 0 tokens), scans remote skills statically against curl|bash/injection patterns, and distills 10KB-26KB SKILL.md manuals into <=500 B capsules (-67.5% total input tokens on our reproducible Dockerfile + Flags SDK benchmark).

Install: `git clone https://github.com/arsh1501a-cpu/skill-vault.git && cd skill-vault && python install.py --target antigravity --fetch-remote`
Repo: https://github.com/arsh1501a-cpu/skill-vault
Benchmarks & Demo: https://arsh1501a-cpu.github.io/skill-vault/

Thanks for considering it!
arsh1501a-cpu
```

---

## 4. Community Posting Eligibility & Platform Rules (Read Before Posting)

### A. Hacker News (`Show HN`)
- **Eligibility Check:**
  - Any registered HN account (even `0` karma) *can* technically submit a `Show HN`, **HOWEVER** brand-new accounts with zero comment/submission history are much more likely to be shadow-flagged as `[dead]` by anti-spam heuristics. If your account is brand new, build genuine helpful comment participation first or check if your submission stays visible on `/shownew`.
  - **Strict Rules:**
    1. Prefix title with **`Show HN:`** and state factually what it is without marketing hype:
       `Show HN: Skill Vault – Zero-idle routing across 107k+ agent skills (-67.5% tokens)`
    2. Link directly to **`https://github.com/arsh1501a-cpu/skill-vault`** (NOT a signup gate or bare marketing waitlist).
    3. **NO voting rings:** Never post the HN thread link asking friends, WhatsApp groups, or X followers to upvote — HN detects coordinated clicks and kills the post.
    4. **Comment Immediately:** Post a transparent 1-paragraph maker comment explaining: (a) how `ZIPS v2` works, (b) why legacy MCP routing cost `+87.7%` more tokens in `Exp B`, (c) explicit honest limitations (`~14.5k` host floor remains, deterministic routing misses implicit phrasing, lossy compression). Stay online 3–4 hours replying candidly.

### B. Reddit Eligibility & Subreddit Rules
> **Check your account first:** Most technical subreddits enforce minimum account age (often 7–30 days) and comment karma, plus the sitewide **~10% self-promotion rule** (if your account history is mostly your own links, moderators remove it as spam).

1. **`r/GeminiAI` (Best Day-1 Reddit Fit):**
   - Native Gemini CLI + Antigravity plugin/sidecar demo + `-67.5%` token reduction + visual GIF/video.
2. **`r/ClaudeAI` / `r/devtools` / `r/SideProject`:**
   - Frame around the **architectural benchmark** (*"I measured why naive MCP skill routers nearly doubled my token bill—here is the open-source pre-inference alternative"*). Attach the `demo-preview.gif` / MP4 + honest caveats.
3. **`r/LocalLLaMA` (Strict Local-Only Fit — Post Carefully):**
   - **Rule:** Strictly for **local / open-weight** workflows, mandatory affiliation disclosure (`I built this`), <10% self-promotion ratio, zero low-effort "vibe-coded" hype.
   - **How to keep it strictly on-topic if eligible:** Lead with the **local deterministic SQLite FTS5 + AST security scanner + `SKILL.md` Telegraph compressor (0 cloud calls during routing/distillation)** and benchmark methodology rather than framing it as a hosted-API wrapper. Skip `r/LocalLLaMA` completely if your Reddit account has mostly promo history or low comment karma.
4. **`r/MachineLearning` (Do NOT Create a Top-Level Post):**
   - Top-level self-promotion posts are removed immediately. If sharing here, post **only** inside their stickied **`[D] Self-Promotion Thread`**.

### C. High-ROI Developer Directories & Long-Tail GEO Channels
1. **`punkpeye/awesome-mcp-servers` / `MCP.so` / `Glama`:**
   - **Important honesty check:** Because Skill Vault's main advantage is avoiding `<mcp_servers>` bloat via `PreInvocation`, ONLY list it in MCP directories highlighting its optional Gemini CLI stdio server (`scripts/server.py`, MIT) while being transparent about its pre-inference design.
2. **Engineering Post on `Dev.to` / `Hashnode`:**
   - Publish a technical teardown adapting `docs/CASE_STUDY.md` titled *"The MCP Router Paradox: Why Giving AI Agents More Tools Doubled Our Token Bill (+87.7%)"* with `rel="canonical"` or clean links back to `https://github.com/arsh1501a-cpu/skill-vault` and `https://arsh1501a-cpu.github.io/skill-vault/`. Both Dev.to and Hashnode rank quickly in Google Search and get picked up by AI crawlers (`PerplexityBot`, `OAI-SearchBot`).
3. **Curated GitHub Awesome Lists (`awesome-ai-agents`, `awesome-gemini`, `awesome-cli`):**
   - Submit clean, rule-compliant 1-line PRs with no marketing adjectives.

---

## 5. Recommended Launch Sequence (5-Day Rollout)

- **Day 1:** Publish `Dev.to` engineering write-up + submit sitemap to Google Search Console & Bing Webmaster Tools + post showcase in `r/GeminiAI` (with `demo-preview.gif` + honest limits).
- **Day 2:** Pitch **`hello@console.dev`** directly + submit optional directory PRs where strictly accurate (`Gemini CLI` / `awesome-ai-agents`).
- **Day 3 (Tuesday–Thursday morning US Pacific ~8–10 AM EST):** Submit **`Show HN`** if HN account history is in good standing, and stay live for Q&A (zero vote solicitation).
- **Day 4–5:** Follow up with **TLDR (`tldr.tech`)** / **Pointer.io** citing initial stars/feedback, and share a short visual X / LinkedIn demo clip (and only then decide whether to send a concise visual pitch to broader AI educators like Vaibhav Sisinty / GrowthSchool once real community feedback is baked in).
