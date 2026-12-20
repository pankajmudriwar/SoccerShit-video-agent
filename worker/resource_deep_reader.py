"""
Deep Resource Context Reader (`worker/resource_deep_reader.py`).
Extracts technical ground truth from GitHub repositories (API + README.md) and
official tool websites/docs/pricing pages into a structured `ResourceDossier`.
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

UA = "FetchUp-Editorial/1.0 (+https://fetchup.xyz)"
MAX_EXCERPT_CHARS = 12000

_INSTALL_CMD_RE = re.compile(
    r"^\s*(?:\$\s*)?(?:pip3?\s+install|uv\s+(?:pip\s+install|tool\s+install)|npm\s+(?:install|i)|"
    r"npx\s+|pnpm\s+(?:add|install)|yarn\s+add|brew\s+install|docker\s+(?:run|pull|compose)|"
    r"curl\s+-[a-zA-Z]*[sSLf]+|winget\s+install|choco\s+install|apt(?:-get)?\s+install|"
    r"cargo\s+install|go\s+install|git\s+clone)\b[^\n]{2,180}",
    re.MULTILINE,
)


class ResourceDossier(BaseModel):
    tool_name: str = ""
    official_url: str = ""
    github_url: str = ""
    stars: Optional[int] = None
    license: str = ""
    language: str = ""
    topics: List[str] = Field(default_factory=list)
    platforms: List[str] = Field(default_factory=list)
    pricing_tier: str = ""
    install_commands: List[str] = Field(default_factory=list)
    usage_steps: List[str] = Field(default_factory=list)
    use_cases: List[str] = Field(default_factory=list)
    pros_cons: Dict[str, List[str]] = Field(default_factory=lambda: {"pros": [], "cons": []})
    raw_excerpt: str = ""
    evidence_url: str = ""


def parse_github_owner_repo(url: str) -> Optional[tuple[str, str]]:
    if not url:
        return None
    m = re.search(r"github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", url)
    if not m:
        return None
    owner = m.group(1)
    repo = re.sub(r"\.git$", "", m.group(2))
    if owner.lower() in {"topics", "explore", "search", "settings", "orgs", "marketplace"}:
        return None
    return owner, repo


def _detect_platforms(text: str) -> List[str]:
    low = (text or "").lower()
    found: List[str] = []
    for label, pats in [
        ("Windows", [r"\bwindows\b", r"\bwin32\b", r"\bwin64\b", r"\bwinget\b"]),
        ("macOS", [r"\bmacos\b", r"\bmac os\b", r"\bhomebrew\b", r"\bbrew install\b"]),
        ("Linux", [r"\blinux\b", r"\bubuntu\b", r"\bdebian\b", r"\bapt install\b"]),
        ("Android", [r"\bandroid\b", r"\bgoogle play\b", r"\bapk\b"]),
        ("iOS", [r"\bios\b", r"\biphone\b", r"\bapp store\b"]),
        ("Web", [r"\bweb app\b", r"\bbrowser\b", r"\bsaas\b", r"\bchrome extension\b"]),
        ("Docker", [r"\bdocker\b", r"\bcontainer\b"]),
    ]:
        if any(re.search(p, low) for p in pats):
            found.append(label)
    return found


def _extract_install_commands(text: str) -> List[str]:
    seen = set()
    cmds: List[str] = []
    # Check fenced code blocks first, then general lines
    for m in _INSTALL_CMD_RE.finditer(text or ""):
        line = m.group(0).strip().lstrip("$").strip()
        if line and line not in seen:
            seen.add(line)
            cmds.append(line)
        if len(cmds) >= 12:
            break
    return cmds


def _extract_sections_by_heading(md_text: str, heading_keywords: tuple[str, ...], limit: int = 6) -> List[str]:
    results: List[str] = []
    lines = (md_text or "").splitlines()
    capture = False
    for line in lines:
        hdr = re.match(r"^#{1,4}\s+(.+)$", line.strip())
        if hdr:
            title_low = hdr.group(1).lower()
            capture = any(k in title_low for k in heading_keywords)
            continue
        if capture:
            cleaned = re.sub(r"^[-*+]\s+|^\d+\.\s+", "", line.strip())
            if cleaned and not cleaned.startswith("```") and len(cleaned) >= 12:
                results.append(cleaned[:240])
                if len(results) >= limit:
                    break
    return results


def _truncate_high_signal_markdown(md_text: str, max_chars: int = MAX_EXCERPT_CHARS) -> str:
    # Strip badge images and HTML comments to keep maximum technical signal
    cleaned = re.sub(r"<!--[\s\S]*?-->", "", md_text or "")
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]*shields\.io[^)]*\)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[:max_chars].rsplit("\n", 1)[0].strip() + "\n\n[Truncated at 12,000 chars]"


def _github_headers(accept: str = "application/vnd.github+json") -> Dict[str, str]:
    headers = {"Accept": accept, "User-Agent": UA}
    tok = (os.getenv("GITHUB_TOKEN") or os.getenv("GITHUB_PAT") or "").strip()
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    return headers


def fetch_github_dossier(github_url: str, fallback_name: str = "") -> ResourceDossier:
    parsed = parse_github_owner_repo(github_url)
    if not parsed:
        return ResourceDossier(tool_name=fallback_name, github_url=github_url)

    owner, repo = parsed
    canon_gh = f"https://github.com/{owner}/{repo}"
    dossier = ResourceDossier(tool_name=fallback_name or repo, github_url=canon_gh)

    # 1. Repo metadata
    try:
        r_meta = requests.get(
            f"https://api.github.com/repos/{owner}/{repo}",
            headers=_github_headers("application/vnd.github+json"),
            timeout=12,
        )
        if r_meta.ok:
            data = r_meta.json()
            dossier.tool_name = fallback_name or data.get("name") or repo
            dossier.stars = data.get("stargazers_count")
            lic = data.get("license") or {}
            dossier.license = str(lic.get("spdx_id") or lic.get("name") or "")
            if dossier.license == "NOASSERTION":
                dossier.license = str(lic.get("name") or "")
            dossier.language = str(data.get("language") or "")
            dossier.topics = [str(t) for t in (data.get("topics") or [])[:10]]
            hp = (data.get("homepage") or "").strip()
            if hp.startswith("http"):
                dossier.official_url = hp
            desc = (data.get("description") or "").strip()
            if desc:
                dossier.use_cases.append(desc)
    except Exception as exc:
        print(f"[DeepReader] GitHub metadata warning for {owner}/{repo}: {exc}")

    # 2. README.md
    readme_text = ""
    try:
        r_rd = requests.get(
            f"https://api.github.com/repos/{owner}/{repo}/readme",
            headers=_github_headers("application/vnd.github.raw+json"),
            timeout=12,
        )
        if r_rd.ok and len(r_rd.text.strip()) > 40:
            readme_text = r_rd.text
    except Exception as exc:
        print(f"[DeepReader] GitHub readme API warning for {owner}/{repo}: {exc}")

    if not readme_text:
        for branch in ("HEAD", "main", "master"):
            try:
                r_raw = requests.get(
                    f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/README.md",
                    headers={"User-Agent": UA},
                    timeout=12,
                )
                if r_raw.ok and len(r_raw.text.strip()) > 40:
                    readme_text = r_raw.text
                    break
            except Exception:
                continue

    if readme_text:
        dossier.evidence_url = dossier.github_url
        dossier.install_commands = _extract_install_commands(readme_text)
        dossier.usage_steps = _extract_sections_by_heading(
            readme_text, ("usage", "quick start", "quickstart", "getting started", "example", "how to")
        )
        features = _extract_sections_by_heading(
            readme_text, ("feature", "highlight", "capability", "why ", "use case")
        )
        for ft in features:
            if ft not in dossier.use_cases:
                dossier.use_cases.append(ft)
        dossier.platforms = _detect_platforms(readme_text)
        if dossier.license and dossier.license.lower() not in ("none", ""):
            dossier.pricing_tier = f"Open Source ({dossier.license})"
        dossier.raw_excerpt = _truncate_high_signal_markdown(readme_text, MAX_EXCERPT_CHARS)

    if not dossier.official_url:
        dossier.official_url = canon_gh
    return dossier


def _clean_html_text(html_body: str) -> tuple[str, List[str]]:
    soup = BeautifulSoup(html_body or "", "html.parser")
    links: List[str] = []
    for a in soup.find_all("a", href=True):
        links.append(a["href"].strip())
    for tag in soup(["script", "style", "nav", "footer", "noscript", "svg", "iframe", "header"]):
        tag.decompose()
    text = soup.get_text("\n", strip=True)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text, links


def fetch_website_dossier(official_url: str, fallback_name: str = "", harvested_summary: str = "") -> ResourceDossier:
    dossier = ResourceDossier(
        tool_name=fallback_name or urlparse(official_url).netloc,
        official_url=official_url,
    )
    if not official_url or not official_url.startswith("http"):
        dossier.raw_excerpt = _truncate_high_signal_markdown(harvested_summary, MAX_EXCERPT_CHARS)
        return dossier

    combined_texts: List[str] = []
    candidate_subpaths: List[str] = []

    try:
        r_main = requests.get(official_url, headers={"User-Agent": UA}, timeout=12)
        if r_main.ok and "text/html" in (r_main.headers.get("Content-Type") or "").lower():
            main_txt, raw_links = _clean_html_text(r_main.text)
            if len(main_txt) > 40:
                combined_texts.append(f"## Official Site ({official_url})\n{main_txt[:6000]}")
            base_host = urlparse(official_url).netloc
            for href in raw_links:
                abs_u = urljoin(official_url, href)
                pu = urlparse(abs_u)
                if pu.netloc == base_host and any(k in pu.path.lower() for k in ("/docs", "/quickstart", "/guide", "/pricing")):
                    if abs_u not in candidate_subpaths and abs_u.rstrip("/") != official_url.rstrip("/"):
                        candidate_subpaths.append(abs_u)
    except Exception as exc:
        print(f"[DeepReader] Website fetch warning for {official_url}: {exc}")

    for sub_url in candidate_subpaths[:2]:
        try:
            r_sub = requests.get(sub_url, headers={"User-Agent": UA}, timeout=10)
            if r_sub.ok and "text/html" in (r_sub.headers.get("Content-Type") or "").lower():
                sub_txt, _ = _clean_html_text(r_sub.text)
                if len(sub_txt) > 120:
                    combined_texts.append(f"## Linked Page ({sub_url})\n{sub_txt[:4500]}")
        except Exception:
            continue

    merged = "\n\n".join(combined_texts).strip()
    if merged:
        dossier.evidence_url = official_url
    if not merged and harvested_summary:
        merged = harvested_summary.strip()

    if merged:
        dossier.install_commands = _extract_install_commands(merged)
        dossier.platforms = _detect_platforms(merged)
        low = merged.lower()
        if "free" in low and ("pro" in low or "pricing" in low or "paid" in low or "/mo" in low):
            dossier.pricing_tier = "Freemium (Free tier + Paid plans)"
        elif "free" in low or "open source" in low:
            dossier.pricing_tier = "Free"
        elif "$" in merged or "pricing" in low:
            dossier.pricing_tier = "Paid / Subscription"
        dossier.raw_excerpt = _truncate_high_signal_markdown(merged, MAX_EXCERPT_CHARS)

    return dossier


def search_github_dossier_fallback(tool_name: str, official_url: str = "") -> Optional[ResourceDossier]:
    """Query GitHub repository search when an official website times out and no github_url was provided."""
    query = re.sub(r"\s+", " ", (tool_name or "").strip())
    if not query or query.lower() == "developer tool":
        return None
    try:
        from urllib.parse import quote as _quote

        search_url = f"https://api.github.com/search/repositories?q={_quote(query)}&sort=stars&per_page=3"
        r = requests.get(search_url, headers=_github_headers(), timeout=12)
        if not r.ok:
            return None
        items = (r.json() or {}).get("items") or []
        for repo in items:
            html_url = str(repo.get("html_url") or "").strip()
            if html_url and parse_github_owner_repo(html_url):
                dossier = fetch_github_dossier(html_url, fallback_name=tool_name)
                if official_url and not dossier.official_url:
                    dossier.official_url = official_url
                elif official_url:
                    dossier.official_url = official_url
                return dossier
    except Exception as exc:
        print(f"[DeepReader] GitHub search fallback warning for '{query}': {exc}")
    return None


def build_resource_dossier(job: Dict[str, Any]) -> ResourceDossier:
    """
    Build a grounded `ResourceDossier` from a Supabase `video_jobs` row.
    Prefers `storyboard_json.meta.resource_bundle`, falling back to URLs in script/description.
    """
    sb_json = job.get("storyboard_json") if isinstance(job.get("storyboard_json"), dict) else {}
    meta = sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {}
    rb = meta.get("resource_bundle") if isinstance(meta.get("resource_bundle"), dict) else {}
    items = rb.get("items") if isinstance(rb.get("items"), list) else []

    primary_item = items[0] if items and isinstance(items[0], dict) else {}
    tool_name = str(primary_item.get("name") or job.get("yt_title") or job.get("topic") or "Developer Tool").strip()
    official_url = str(primary_item.get("official_url") or primary_item.get("url") or "").strip()
    github_url = str(primary_item.get("github_url") or "").strip()
    harvested_summary = str(rb.get("summary") or primary_item.get("summary") or job.get("yt_description") or "").strip()

    # Scan script & text for GitHub or official URLs if missing
    blob = "\n".join([
        official_url,
        github_url,
        str(job.get("generated_script") or ""),
        str(job.get("raw_text") or ""),
        str(job.get("yt_description") or ""),
    ])
    if not github_url:
        gh_match = re.search(r"https?://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", blob)
        if gh_match:
            github_url = gh_match.group(0)

    if not official_url and not github_url:
        url_match = re.search(r"https?://[^\s)\"'>]+", blob)
        if url_match:
            cand = url_match.group(0)
            if "youtube.com" not in cand and "youtu.be" not in cand:
                official_url = cand

    if github_url and parse_github_owner_repo(github_url):
        dossier = fetch_github_dossier(github_url, fallback_name=tool_name)
        if official_url and official_url != dossier.github_url:
            dossier.official_url = official_url
        return dossier

    if official_url:
        dossier = fetch_website_dossier(official_url, fallback_name=tool_name, harvested_summary=harvested_summary)
        if not dossier.raw_excerpt or (harvested_summary and dossier.raw_excerpt == _truncate_high_signal_markdown(harvested_summary, MAX_EXCERPT_CHARS)):
            gh_fallback = search_github_dossier_fallback(tool_name, official_url=official_url)
            if gh_fallback and gh_fallback.raw_excerpt:
                return gh_fallback
        return dossier

    gh_fallback = search_github_dossier_fallback(tool_name)
    if gh_fallback and gh_fallback.raw_excerpt:
        return gh_fallback

    return ResourceDossier(
        tool_name=tool_name,
        raw_excerpt=_truncate_high_signal_markdown(harvested_summary or str(job.get("generated_script") or ""), MAX_EXCERPT_CHARS),
    )
