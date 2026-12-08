# Third-Party Notices & Ecosystem Attribution

**Skill Vault (ZIPS Engine)** is an original clean-room MIT-licensed project created by `arsh1501a-cpu` with Antigravity (Google DeepMind) as AI engineering contributor.

## Clean-Room & Copyright Compliance

1. **Zero Copyleft / Third-Party Code Inclusion:**
   - All source code in this repository is original and released under the [MIT License](LICENSE).
   - No source files, prompts, or binaries from GPLv3 projects (including `tinyhumansai/openhuman`), proprietary IDE bundles, or private marketplace packages are copied or redistributed here.
2. **Dynamic Upstream Catalogs (Runtime Only):**
   - When the user explicitly refreshes or loads remote skills, Skill Vault queries public HTTPS APIs/endpoints maintained by independent open ecosystems (not bundled in this git repository):
     - **Nous Research Hermes Agent Skills Index** (`https://hermes-agent.nousresearch.com/docs/api/skills.json` — upstream project `NousResearch/hermes-agent`, MIT License).
     - **ClawHub Public Skills Registry** (`https://clawhub.ai` — upstream ecosystem `openclaw/clawhub`, MIT License).
     - **skills.sh Public Ecosystem** (`https://skills.sh` — upstream CLI `vercel-labs/skills`, MIT License).
   - Each remote `SKILL.md` remains the intellectual property of its respective author/license. Skill Vault never commits scraped skill corpora, user plugin directories, or local `.gemini` caches into Git.
3. **Host Integration APIs:**
   - The optional SwarmUI-style AuxPane adapter supports Antigravity's runtime `sidecar_sdk` contract cleanly via dynamic runtime resolution when launched inside an Antigravity AuxPane host, falling back to a standalone Python/Node loopback server outside Antigravity with zero bundled host binaries or source files.
4. **Architectural Design Inspiration:**
   - The CLI-first developer distribution flow and product documentation showcase pattern are inspired by open developer tooling (such as Open Interpreter) while remaining a completely separate, independently authored implementation.
