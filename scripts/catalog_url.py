"""SSRF-safe URL derivation and guarded HTTPS fetcher for remote SKILL.md catalogs."""

from __future__ import annotations

import ipaddress
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

HERMES_INDEX_URL = "https://hermes-agent.nousresearch.com/docs/api/skills.json"
CLAWHUB_SKILLS_API = "https://clawhub.ai/api/v1/skills"
GITHUB_RAW = "https://raw.githubusercontent.com"
GITHUB_REPOS_API = "https://api.github.com/repos"

ALLOWED_HOSTS: frozenset[str] = frozenset(
    {
        "raw.githubusercontent.com",
        "clawhub.ai",
        "api.github.com",
        "hermes-agent.nousresearch.com",
    }
)

SKILLS_SH_BASE_DIRS: tuple[str, ...] = ("", "skills/", ".agents/skills/", ".claude/skills/")
SKILLS_SH_BRANCHES: tuple[str, ...] = ("main", "master")
_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def is_safe_segment(value: str | None) -> bool:
    """Return True when a URL path segment contains only safe single-segment chars."""
    if not value or value in {".", ".."}:
        return False
    return bool(_SAFE_SEGMENT_RE.match(value))


def validate_allowed_https_url(url: str) -> str:
    """Validate that url uses HTTPS on an allowlisted public host with no credentials."""
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme != "https":
        raise ValueError(f"Blocked non-HTTPS URL scheme: {parsed.scheme!r}")
    if parsed.username or parsed.password:
        raise ValueError("Blocked URL containing embedded credentials")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        raise ValueError(f"Blocked non-allowlisted host: {host!r}")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError(f"Blocked direct IP address host: {host!r}")
    return parsed.geturl()


class _GuardedRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Validate every HTTP redirect hop against the HTTPS host allowlist."""

    def redirect_request(  # type: ignore[override]
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        validate_allowed_https_url(resolved)
        redirected = super().redirect_request(req, fp, code, msg, headers, resolved)
        if redirected is not None:
            for h in ("Authorization", "Proxy-Authorization", "Cookie"):
                redirected.remove_header(h)
        return redirected


_OPENER = urllib.request.build_opener(_GuardedRedirectHandler())


def http_get_bytes(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    max_bytes: int = 512 * 1024,
    timeout: float = 12.0,
) -> tuple[int, dict[str, str], bytes]:
    """Fetch HTTPS bytes safely with allowlist validation, redirect checks, and size cap."""
    clean_url = validate_allowed_https_url(url)
    req_headers = {"User-Agent": "antigravity-skill-vault/1.0"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(clean_url, headers=req_headers, method="GET")
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            chunks: list[bytes] = []
            total = 0
            while True:
                buf = resp.read(65536)
                if not buf:
                    break
                total += len(buf)
                if total > max_bytes:
                    raise ValueError(f"Response exceeded max_bytes={max_bytes}: {clean_url}")
                chunks.append(buf)
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return int(resp.status), resp_headers, b"".join(chunks)
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            return 304, {k.lower(): v for k, v in exc.headers.items()}, b""
        raise


def download_url_from_docs_path(docs_path: str | None) -> str | None:
    """Resolve Hermes bundled/optional docsPath into a raw GitHub SKILL.md URL."""
    if not docs_path:
        return None
    parts = docs_path.strip("/").split("/")
    if len(parts) != 3:
        return None
    root_map = {"bundled": "skills", "optional": "optional-skills"}
    root_dir = root_map.get(parts[0])
    if root_dir is None:
        return None
    category, prefixed_slug = parts[1], parts[2]
    prefix = f"{category}-"
    skill = prefixed_slug.removeprefix(prefix)
    if not is_safe_segment(category) or not is_safe_segment(skill):
        return None
    return f"{GITHUB_RAW}/NousResearch/hermes-agent/main/{root_dir}/{category}/{skill}/SKILL.md"


def download_url_from_github_source(source_url: str | None) -> str | None:
    """Rewrite a GitHub blob/tree URL into a raw.githubusercontent.com SKILL.md URL."""
    if not source_url:
        return None
    clean = source_url.strip()
    if "?" in clean or "#" in clean:
        return None
    for prefix in ("https://github.com/", "http://github.com/"):
        if clean.startswith(prefix):
            rest = clean[len(prefix) :]
            break
    else:
        return None

    parts = rest.split("/", 4)
    if len(parts) < 5:
        return None
    owner, repo, kind, branch, path = parts
    path = path.strip("/")
    if not all(is_safe_segment(seg) for seg in (owner, repo, branch, *path.split("/"))):
        return None

    raw = f"{GITHUB_RAW}/{owner}/{repo}/{branch}/{path}"
    if kind == "blob":
        if "/" not in raw:
            return None
        parent, filename = raw.rsplit("/", 1)
        if filename == "SKILL.md":
            return raw
        if filename.lower().endswith(".md"):
            return f"{parent}/SKILL.md"
        return f"{raw}/SKILL.md"
    if kind == "tree":
        return f"{raw}/SKILL.md"
    return None


def parse_skills_sh_ref(
    source_url: str | None, install_identifier: str | None
) -> tuple[str, str, str] | None:
    """Extract (owner, repo, skill) from skills.sh URLs or install identifiers."""
    candidates: list[str] = []
    if source_url:
        s = source_url.strip()
        for prefix in ("https://skills.sh/", "http://skills.sh/"):
            if s.startswith(prefix):
                candidates.append(s[len(prefix) :])
    if install_identifier and install_identifier.startswith("skills-sh/"):
        candidates.append(install_identifier[len("skills-sh/") :])

    for raw in candidates:
        parts = [p for p in raw.strip("/").split("/") if p]
        if len(parts) == 3 and all(is_safe_segment(p) for p in parts):
            return parts[0], parts[1], parts[2]
    return None


def skills_sh_candidate_urls(owner: str, repo: str, skill: str) -> list[str]:
    """Generate conventional GitHub raw SKILL.md candidate URLs for a skills.sh entry."""
    urls: list[str] = []
    for branch in SKILLS_SH_BRANCHES:
        for base in SKILLS_SH_BASE_DIRS:
            urls.append(f"{GITHUB_RAW}/{owner}/{repo}/{branch}/{base}{skill}/SKILL.md")
    return urls


def derive_skill_urls(item: dict[str, Any]) -> tuple[str | None, list[str]]:
    """Return (primary_url, candidate_fallback_urls) for a catalog entry."""
    docs_url = download_url_from_docs_path(item.get("docsPath"))
    if docs_url:
        return docs_url, [docs_url]

    gh_url = download_url_from_github_source(item.get("sourceUrl"))
    if gh_url:
        return gh_url, [gh_url]

    source = str(item.get("source") or "").strip().lower()
    if source == "clawhub":
        ident = str(item.get("identifier") or "").strip()
        if not ident:
            inst = str(item.get("installIdentifier") or "").strip()
            ident = inst.removeprefix("clawhub/")
        if is_safe_segment(ident):
            url = f"{CLAWHUB_SKILLS_API}/{ident}/file?path=SKILL.md"
            return url, [url]

    ref = parse_skills_sh_ref(item.get("sourceUrl"), item.get("installIdentifier"))
    if ref is not None:
        cands = skills_sh_candidate_urls(*ref)
        return cands[0], cands

    return None, []


def fetch_skill_markdown(
    *,
    primary_url: str | None,
    source_url: str | None,
    install_identifier: str | None,
    fetcher: Callable[[str], tuple[int, dict[str, str], bytes]] = http_get_bytes,
) -> tuple[str, str]:
    """Fetch remote SKILL.md text using candidate URLs and optional GitHub tree lookup."""
    candidates: list[str] = []
    if primary_url:
        candidates.append(primary_url)
    ref = parse_skills_sh_ref(source_url, install_identifier)
    if ref is not None:
        for cand in skills_sh_candidate_urls(*ref):
            if cand not in candidates:
                candidates.append(cand)

    last_err: Exception | None = None
    for cand in candidates:
        try:
            status, _, body = fetcher(cand)
            if 200 <= status < 300 and body.strip():
                return cand, body.decode("utf-8", errors="replace")
        except (OSError, urllib.error.URLError, ValueError, RuntimeError) as exc:
            last_err = exc
            continue

    if ref is not None:
        owner, repo, skill = ref
        for branch in SKILLS_SH_BRANCHES:
            tree_url = f"{GITHUB_REPOS_API}/{owner}/{repo}/git/trees/{branch}?recursive=1"
            try:
                status, _, body = fetcher(tree_url)
                if not (200 <= status < 300):
                    continue
                tree = json.loads(body.decode("utf-8"))
                matches = [
                    node["path"]
                    for node in tree.get("tree", [])
                    if isinstance(node, dict)
                    and node.get("type") == "blob"
                    and str(node.get("path", "")).endswith(f"/{skill}/SKILL.md")
                ]
                if len(matches) == 1:
                    resolved = f"{GITHUB_RAW}/{owner}/{repo}/{branch}/{matches[0]}"
                    r_status, _, r_body = fetcher(resolved)
                    if 200 <= r_status < 300 and r_body.strip():
                        return resolved, r_body.decode("utf-8", errors="replace")
            except (OSError, urllib.error.URLError, ValueError, RuntimeError) as exc:
                last_err = exc

    if last_err is not None:
        raise RuntimeError(f"Failed to fetch SKILL.md: {last_err}") from last_err
    raise ValueError("This catalog entry has no direct SKILL.md download URL")
