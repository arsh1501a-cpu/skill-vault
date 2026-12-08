# Security Policy & Honest Preflight Disclaimers

## Security Architecture (Local-First Defense-in-Depth)

1. **Local-First Trust Boundary (`trust.json`):**
   - **Remote auto-injection is OFF by default** (`allow_remote_inject: false`). In default operation, `PreInvocation` only routes **locally installed skills** (`~/.gemini/config/plugins/*/skills/`, `~/.gemini/config/skills/`, `~/.gemini/config/skill-vault/custom/`) plus skills you explicitly inspected and approved/installed via `skill-vault approve <id>` or `skill-vault install-skill <id>`.
   - Unapproved third-party catalog entries appear as offline search/discovery suggestions (`Direct SKILL.md` vs. `Metadata Only`) rather than silently entering system context unless `--allow-remote-inject` is explicitly enabled.
2. **SSRF Allowlist & Deterministic URL Rewriting (`scripts/catalog_url.py`):**
   - Direct outbound HTTPS requests are restricted strictly to `ALLOWED_HOSTS`: **`raw.githubusercontent.com`**, **`clawhub.ai`**, **`api.github.com`**, and **`hermes-agent.nousresearch.com`**.
   - Catalog metadata pointing to `https://github.com/...` or `https://skills.sh/...` is parsed locally and rewritten into `raw.githubusercontent.com` or `api.github.com` endpoints; HTML portals, loopback/private IPs, embedded credentials, and non-HTTPS schemes (`http://`, `file://`, `ftp://`) are blocked (`ValueError`), and redirect hops re-check `ALLOWED_HOSTS` while stripping auth/cookie headers.
3. **Python AST + Static Preflight Screen (`scripts/scanner.py`):**
   - Before caching, approving, or installing a skill natively, Skill Vault runs `python-ast+markdown-static`:
     - Parses Markdown fenced Python blocks and bundled `.py` scripts with Python's stdlib **`ast.parse()` / `ast.NodeVisitor`** to flag dynamic execution (`eval`, `exec`, `compile`, `__import__`), `subprocess(..., shell=True)`, `os.system`, unsafe deserialization (`pickle.loads`, `marshal.loads`), obfuscated decode calls, and network + secret-path (`os.environ`, `.ssh`, `.aws`) combinations.
     - Scans shell commands (`curl | bash`, `wget | sh`, `Invoke-Expression`, `-EncodedCommand`), Base64-decoded payload strings, hidden HTML comment injection instructions, and Unicode bidi/zero-width steganography.
   - Blocked remote skills are recorded in `scan_blocklist.json` and refused during native installation.
4. **Secret-File Peeking Guard (`scripts/trigger_index.py`):**
   - When extracting import tokens from mentioned workspace paths, Skill Vault skips `.env`, `.env.*`, `*secret*`, `*credential*`, `id_rsa*`, `id_ed25519*`, and `*.pem/*.key/*.p12/*.pfx/*.keystore`, reading at most `2,048` header bytes locally without echoing user source code into prompts.
5. **Loopback Sidecar Display (`sidecars/zips_ui/`):**
   - Binds strictly to `127.0.0.1`, avoids `innerHTML =` HTML-string sinks and external CDN dependencies, uses `SECURITY_HEADERS` (`default-src 'self'; object-src 'none'; frame-ancestors 'self'`) in standalone mode, and runs read-only endpoints.

## Honest Limitations & Non-Guarantees

- **Static Preflight Is NOT a Malware Guarantee or Sandbox:** `scripts/scanner.py` is a deterministic static preflight filter—novel obfuscation, subtle prompt injection, or malicious runtime behavior inside scripts you execute can bypass static rules. Always read any third-party `SKILL.md` and `scripts/` before installing or running commands on sensitive projects.
- **Compression Loss Risk:** In compact `capsule` mode (`<= 500 B`), Telegraph distillation intentionally strips examples and nuances (use default **`adaptive` lossless mode** or `mode=full` when procedural fidelity matters).
- **Heuristic Routing Can Miss or Misfire:** Pre-inference keyword/import signals cannot understand implicit domain requests as deeply as semantic reasoning.
- **No Warranty:** Provided "AS IS" under the [MIT License](./LICENSE). Report vulnerabilities via GitHub Security Advisories on `arsh1501a-cpu/skill-vault`.
