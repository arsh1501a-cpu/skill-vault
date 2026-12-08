# Security Policy & Disclaimers

## Security Architecture (Defense-in-Depth)

1. **HTTPS Allowlist & Redirect Validation (`scripts/catalog_url.py`):**
   - Only HTTPS URLs from explicitly allowlisted skill origins (`raw.githubusercontent.com`, `github.com`, `clawhub.ai`, `hermes-agent.nousresearch.com`, `skills.sh`) are resolved; loopback/private IPs and non-HTTPS schemes (`file://`, `http://`, `ftp://`) are blocked (`SSRF` protection).
2. **Pre-Execution AST / Static Skill Scanner (`scripts/scanner.py`):**
   - Every remotely fetched `SKILL.md` is scanned deterministically before caching or capsule injection for dangerous patterns (e.g., `curl | bash` / `wget | sh` remote code pipe execution, encoded payload obfuscation, hidden instruction injection). Blocked skills are quarantined in local `scan_blocklist.json` and skipped cleanly.
3. **Secret-File Peeking Guard (`scripts/trigger_index.py`):**
   - When inspecting filenames mentioned in prompts to extract import patterns, Skill Vault **strictly skips** `.env`, `.env.*`, `*secret*`, `*credential*`, `id_rsa*`, `id_ed25519*`, and `*.pem/*.key/*.p12/*.pfx/*.keystore`, and reads at most `2,048` bytes of non-secret headers without echoing raw source code into prompts.
4. **Loopback-Only Sidecar UI & Strict CSP:**
   - The Sidecar Display binds exclusively to `127.0.0.1`, avoids `innerHTML` with untrusted content (renders via `textContent` / safe DOM constructors per modern web security best practices), and runs read-only unless explicitly toggled by user action on localhost.

## Honest Limitations & Safety Disclaimers

- **Deterministic Routing Can Make Mistakes:** Pre-inference heuristic matching (imports, paths, FTS5 BM25) can miss an ambiguous implicit domain need OR falsely trigger on unusual wording (though strict multi-term, script-affinity, and threshold gates minimize false positives).
- **Compression Loss Risk:** Distilling a `25 KB` manual into a `<= 500 B` Telegraph micro-capsule prioritizes breaking changes, deontic constraints (`MUST`/`NEVER`), security tables, and canonical imports — niche API details or prose examples are intentionally omitted. Always consult full upstream docs for security-critical or production changes.
- **No Warranty:** Provided "AS IS" under the MIT License. Users are responsible for reviewing code, Dockerfiles, cloud deployments, and third-party skills before execution.
- **Reporting Vulnerabilities:** Please open a GitHub Security Advisory on `arsh1501a-cpu/skill-vault` rather than posting unpatched exploits publicly.
