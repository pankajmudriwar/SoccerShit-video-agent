"""
InsiderForce-Style Long-Form Trend Scout v2 (`worker/longform_trend_scout.py`).
Completely isolated from the 9:16 Shorts pipeline.
Fetches live, bounded, proof-ready developer signals in parallel:
  1. GitHub Trending / high-velocity open-source repos (stars/activity + README snippet)
  2. Hacker News top + Show HN technical posts (Firebase API / Algolia API)
  3. Official release notes, changelogs, and engineering blogs (RSS/Atom)
  4. Reproducible official documentation guides (evergreen fallback with commands)

Every surfaced pitch passes a hard Proof-Ready Gate:
  - Reachable HTTP-200 primary source URL (`proof_source_url`)
  - Freshness check (last 7-30d, or evergreen official doc with reproducible command)
  - Extracted concrete proof (command/install snippet, code, benchmark, release/license)
  - Deduplication against recently published/queued channel topics (`worker/topic_dedup.py`)
  - Auto-rejection of unconfirmed rumors, vaporware, and generic clickbait essays

Usage (dry-run, no Supabase or API secrets required):
  python3 -m worker.longform_trend_scout --dry-run
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional, Tuple
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from worker.audience import (
    CONTENT_PILLAR_WEIGHTS,
    allocate_by_pillar_weights,
    classify_content_pillar,
    compute_freshness_score,
    compute_proof_score,
    discovery_queries,
    evergreen_candidates,
    extract_concrete_proof,
    extract_repo_name,
    fetch_general_tech_feeds,
    http_get,
    is_vaporware_or_rumor,
    parse_date_iso,
    performance,
    ranked_candidates,
    topic,
    verify_primary_source,
)

try:
    from worker.llm_router import call_with_fallback
except ImportError:
    from llm_router import call_with_fallback


FormatType = Literal[
    "business_moat_breakdown",
    "hidden_mechanism_explainer",
    "industry_clash_showdown",
    "systemic_shift_documentary",
]


class LongformPitch(BaseModel):
    title: str
    format_type: FormatType
    target_duration_min: int = Field(default=6, ge=5, le=7)
    watch_hour_score: int = Field(default=90, ge=1, le=100)
    paradox_hook: str
    open_loop_question: str
    unspoken_catch: str
    thumbnail_metric: str
    thumbnail_circled_word: str
    act_outline: List[str] = Field(min_length=6, max_length=6)
    source_urls: List[str] = Field(default_factory=list)
    related_shorts_topics: List[str] = Field(default_factory=list)
    # Content Engine v2 proof-ready & backward-compatible fields
    hook: str = ""
    why_watch: str = ""
    key_takeaway: str = ""
    proof_source_url: str = ""
    repo_name: str = ""
    implementation_preview: str = ""
    freshness_date: str = ""
    proof_score: int = Field(default=0, ge=0, le=100)
    pillar: str = ""
    why_now: str = ""


class LongformScoutOutput(BaseModel):
    pitches: List[LongformPitch] = Field(min_length=1, max_length=9)


def _fetch_repo_readme_snippet(full_name: str, default_branch: str = "HEAD", timeout: int = 4) -> str:
    """Fetch a bounded leading slice of a GitHub repo README for concrete command/code proof."""
    clean = (full_name or "").strip().strip("/")
    if not clean or "/" not in clean:
        return ""
    branch = (default_branch or "HEAD").strip() or "HEAD"
    for fname in ("README.md", "readme.md"):
        raw_url = f"https://raw.githubusercontent.com/{clean}/{branch}/{fname}"
        resp = http_get(raw_url, timeout=timeout, max_bytes=8192)
        if resp.ok and resp.status_code == 200 and resp.text.strip():
            return resp.text[:6000]
    return ""


def _parse_github_trending_html(limit: int = 8, timeout: int = 6) -> List[Dict[str, Any]]:
    """Fallback scraper for https://github.com/trending?since=daily if Search API is rate-limited."""
    resp = http_get("https://github.com/trending?since=daily", timeout=timeout, max_bytes=200_000)
    if not resp.ok or resp.status_code != 200:
        return []
    blocks = re.findall(r"<article[^>]*class=\"Box-row\"[^>]*>(.*?)</article>", resp.text, re.S)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    repos: List[Dict[str, Any]] = []
    for blk in blocks[: max(limit * 2, 12)]:
        m_slug = re.search(r'<h2[^>]*>.*?<a[^>]*href="(/[^"]+)"', blk, re.S)
        if not m_slug:
            continue
        slug = m_slug.group(1).strip().strip("/")
        if "/" not in slug:
            continue
        m_desc = re.search(r'<p[^>]*class="col-9[^"]*"[^>]*>(.*?)</p>', blk, re.S)
        desc = re.sub(r"<[^>]+>", " ", m_desc.group(1) if m_desc else "").strip()
        desc = re.sub(r"\s+", " ", desc)[:200]
        m_lang = re.search(r'itemprop="programmingLanguage"[^>]*>\s*([^<]+)', blk)
        lang = m_lang.group(1).strip() if m_lang else ""
        repos.append({
            "name": slug,
            "repo_name": slug,
            "stars": 0,
            "description": desc or f"Trending GitHub repository {slug}",
            "url": f"https://github.com/{slug}",
            "proof_source_url": f"https://github.com/{slug}",
            "language": lang,
            "license": "",
            "freshness_date": today,
            "default_branch": "HEAD",
            "source_type": "github_trending",
        })
        if len(repos) >= limit:
            break
    return repos


def fetch_github_trending_repos(limit: int = 12, timeout: int = 6) -> List[Dict[str, Any]]:
    """Fetch high-velocity open-source AI/agent/dev repos in parallel with README proof snippets."""
    since_7d = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
    since_14d = (datetime.now(timezone.utc) - timedelta(days=14)).strftime("%Y-%m-%d")
    per_page = max(4, min(limit, 15))
    queries = [
        f"https://api.github.com/search/repositories?q=created:>{since_7d}+stars:>20&sort=stars&order=desc&per_page={per_page}",
        f"https://api.github.com/search/repositories?q=pushed:>{since_14d}+stars:>250+topic:ai&sort=updated&order=desc&per_page={per_page}",
    ]
    headers = {"Accept": "application/vnd.github+json"}
    gh_token = (os.getenv("GITHUB_TOKEN") or os.getenv("GITHUB_PAT") or "").strip()
    if gh_token:
        headers["Authorization"] = f"Bearer {gh_token}"

    def _query(url: str) -> List[Dict[str, Any]]:
        try:
            r = http_get(url, headers=headers, timeout=timeout, max_bytes=262_144)
            if not r.ok or r.status_code != 200:
                return []
            payload = json.loads(r.text or "{}")
            return list(payload.get("items") or [])
        except Exception:
            return []

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(_query, queries))

    raw_items: List[Dict[str, Any]] = []
    seen_names: set[str] = set()
    for batch in results:
        for it in batch:
            full_name = str(it.get("full_name") or "").strip()
            html_url = str(it.get("html_url") or "").strip()
            if not full_name or full_name in seen_names or not html_url.startswith("https://github.com/"):
                continue
            desc = str(it.get("description") or "").strip()[:220]
            if is_vaporware_or_rumor(full_name + " " + desc, desc, html_url):
                continue
            seen_names.add(full_name)
            lic_obj = it.get("license") or {}
            lic_name = str(lic_obj.get("spdx_id") or lic_obj.get("name") or "").strip()
            if lic_name.upper() == "NOASSERTION":
                lic_name = ""
            fresh = parse_date_iso(str(it.get("pushed_at") or it.get("updated_at") or it.get("created_at") or "")) or ""
            raw_items.append({
                "name": full_name,
                "repo_name": full_name,
                "stars": int(it.get("stargazers_count") or 0),
                "description": desc or f"Open-source repository {full_name}",
                "url": html_url,
                "proof_source_url": html_url,
                "language": str(it.get("language") or ""),
                "license": lic_name,
                "freshness_date": fresh,
                "default_branch": str(it.get("default_branch") or "HEAD"),
                "source_type": "github_search",
            })

    if not raw_items:
        raw_items = _parse_github_trending_html(limit=limit, timeout=timeout)

    raw_items = sorted(raw_items, key=lambda r: int(r.get("stars") or 0), reverse=True)[:limit]
    if not raw_items:
        return []

    # Parallel README snippet extraction for concrete install/code proof
    def _enrich_repo(repo: Dict[str, Any]) -> Dict[str, Any]:
        readme = _fetch_repo_readme_snippet(
            repo.get("repo_name") or repo.get("name") or "",
            repo.get("default_branch") or "HEAD",
            timeout=min(timeout, 4),
        )
        proof = extract_concrete_proof(
            readme,
            url=repo.get("url") or "",
            fallback_desc=repo.get("description") or "",
            license_name=repo.get("license") or "",
            stars=int(repo.get("stars") or 0),
        )
        pillar = classify_content_pillar(
            f"{repo.get('name', '')} {repo.get('description', '')} {repo.get('language', '')}",
            repo.get("url") or "",
        )
        return {
            **repo,
            "pillar": pillar,
            "implementation_preview": proof.get("implementation_preview") or "",
            "proof_kind": proof.get("proof_kind") or "none",
            "has_proof": bool(proof.get("has_proof")),
            "readme_excerpt": re.sub(r"\s+", " ", readme)[:360],
        }

    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(_enrich_repo, raw_items))


def fetch_hacker_news_top(limit: int = 15, timeout: int = 6) -> List[Dict[str, Any]]:
    """Fetch Hacker News top + Show HN technical stories in parallel with tight timeouts."""
    def _fetch_firebase_top() -> List[Dict[str, Any]]:
        try:
            r = http_get("https://hacker-news.firebaseio.com/v0/topstories.json", timeout=timeout, max_bytes=65_536)
            if not r.ok or r.status_code != 200:
                return []
            ids = (json.loads(r.text or "[]") or [])[: max(limit * 2, 24)]
        except Exception as exc:
            print(f"[LongformScout] HN topstories warning: {exc}")
            return []

        def _fetch_item(sid: int) -> Optional[Dict[str, Any]]:
            try:
                ir = http_get(
                    f"https://hacker-news.firebaseio.com/v0/item/{sid}.json",
                    timeout=min(timeout, 4),
                    max_bytes=32_768,
                )
                if not ir.ok or ir.status_code != 200:
                    return None
                item = json.loads(ir.text or "{}") or {}
                title = str(item.get("title") or "").strip()
                url = str(item.get("url") or "").strip()
                # Skip Ask/Tell HN without a primary external https:// source
                if not title or not url.startswith("https://"):
                    return None
                if is_vaporware_or_rumor(title, str(item.get("text") or ""), url):
                    return None
                ts = item.get("time")
                fresh = datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d") if ts else ""
                score = int(item.get("score") or 0)
                return {
                    "title": title,
                    "description": str(item.get("text") or title)[:220],
                    "score": score,
                    "url": url,
                    "proof_source_url": url,
                    "repo_name": extract_repo_name(url),
                    "freshness_date": fresh,
                    "pillar": classify_content_pillar(title, url),
                    "source_type": "hacker_news_top",
                }
            except Exception:
                return None

        with ThreadPoolExecutor(max_workers=10) as pool:
            items = [x for x in pool.map(_fetch_item, ids) if x is not None]
        return sorted(items, key=lambda x: int(x.get("score") or 0), reverse=True)

    def _fetch_show_hn() -> List[Dict[str, Any]]:
        try:
            url = (
                "https://hn.algolia.com/api/v1/search_by_date"
                "?tags=show_hn&numericFilters=points>25&hitsPerPage=15"
            )
            r = http_get(url, timeout=timeout, max_bytes=131_072)
            if not r.ok or r.status_code != 200:
                return []
            hits = (json.loads(r.text or "{}") or {}).get("hits") or []
            out: List[Dict[str, Any]] = []
            for h in hits:
                title = str(h.get("title") or "").strip()
                link = str(h.get("url") or "").strip()
                if not title or not link.startswith("https://"):
                    continue
                if is_vaporware_or_rumor(title, str(h.get("story_text") or ""), link):
                    continue
                fresh = parse_date_iso(str(h.get("created_at") or "")) or ""
                out.append({
                    "title": title,
                    "description": str(h.get("story_text") or title)[:220],
                    "score": int(h.get("points") or 0),
                    "url": link,
                    "proof_source_url": link,
                    "repo_name": extract_repo_name(link),
                    "freshness_date": fresh,
                    "pillar": classify_content_pillar(title, link),
                    "source_type": "show_hn",
                })
            return out
        except Exception as exc:
            print(f"[LongformScout] Show HN Algolia warning: {exc}")
            return []

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_top = pool.submit(_fetch_firebase_top)
        f_show = pool.submit(_fetch_show_hn)
        top_items = f_top.result()
        show_items = f_show.result()

    merged: List[Dict[str, Any]] = []
    seen_urls: set[str] = set()
    # Interleave Show HN (high technical build signal) and HN top stories
    max_len = max(len(show_items), len(top_items))
    for i in range(max_len):
        for bucket in (show_items, top_items):
            if i >= len(bucket):
                continue
            cand = bucket[i]
            u = cand["url"]
            if u in seen_urls:
                continue
            seen_urls.add(u)
            merged.append(cand)
            if len(merged) >= limit:
                return merged
    return merged


def _compact_text(text: str, max_len: int) -> str:
    """Truncate text cleanly at a word boundary with zero mid-word cuts."""
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if len(clean) <= max_len:
        return clean
    clipped = clean[:max_len]
    if " " in clipped:
        clipped = clipped.rsplit(" ", 1)[0]
    return clipped.rstrip(" ,;:-—–")


def _build_pitch_from_signal(
    *,
    title: str,
    url: str,
    desc: str,
    repo_name: str = "",
    implementation_preview: str = "",
    freshness_date: str = "",
    proof_score: int = 0,
    pillar: str = "",
    format_type: FormatType = "hidden_mechanism_explainer",
    watch_hour_score: int = 84,
    why_now: str = "",
) -> Dict[str, Any]:
    clean_title = _compact_text(title, 88)
    clean_desc = (desc or clean_title).strip()
    clean_preview = _compact_text(implementation_preview or clean_desc, 140)
    chosen_pillar = pillar or classify_content_pillar(f"{clean_title} {clean_desc}", url)
    hook = (
        f"What does {repo_name} actually change? {_compact_text(clean_desc, 110)}"
        if repo_name
        else f"Behind {_compact_text(clean_title, 68)}: the engineering mechanism actually doing the work."
    )
    open_loop = (
        "Where does this approach hold up under real production constraints?"
        if repo_name
        else "What concrete limitation or tradeoff shows up in real use?"
    )
    catch = (
        f"Verify setup and license directly in {repo_name}."
        if repo_name
        else "Verify specs, limits, and version compatibility against the primary source."
    )
    takeaway = clean_preview or catch
    acts = [
        f"The concrete problem behind {repo_name or _compact_text(clean_title, 44)}",
        _compact_text(clean_desc, 90) or _compact_text(clean_title, 90),
        "Trace the core architecture or command workflow",
        "Inspect measured tradeoffs, limits, and license/cost terms",
        "Where edge cases or production constraints break it",
        "Who should adopt it today vs stick with existing tools",
    ]
    return LongformPitch(
        title=clean_title,
        format_type=format_type,
        paradox_hook=hook,
        open_loop_question=open_loop,
        unspoken_catch=catch,
        act_outline=acts,
        thumbnail_metric="REAL PROOF" if proof_score >= 70 else "INSIDE LOOK",
        thumbnail_circled_word="INSIDE" if repo_name else "WHY",
        watch_hour_score=max(1, min(100, int(watch_hour_score))),
        source_urls=[url],
        hook=hook,
        why_watch=open_loop,
        key_takeaway=takeaway,
        proof_source_url=url,
        repo_name=repo_name,
        implementation_preview=clean_preview,
        freshness_date=freshness_date,
        proof_score=max(0, min(100, int(proof_score))),
        pillar=chosen_pillar,
        why_now=why_now,
    ).model_dump()


def _fallback_pitches(
    gh_repos: List[Dict[str, Any]],
    hn_stories: List[Dict[str, Any]],
    shorts_topics: List[str],
    rss_stories: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Build verified developer-niche fallback pitches from live GitHub, release/blog, and HN signals."""
    result: List[Dict[str, Any]] = []
    seen_urls: set[str] = set()

    for repo in gh_repos or []:
        name = str(repo.get("repo_name") or repo.get("name") or "").strip()
        url = str(repo.get("proof_source_url") or repo.get("url") or "").strip()
        desc = str(repo.get("description") or "").strip()
        if not name or not url.startswith("https://github.com/") or url in seen_urls:
            continue
        if not (topic(f"{name} {desc}") or classify_content_pillar(f"{name} {desc}", url)):
            continue
        if is_vaporware_or_rumor(f"{name} {desc}", desc, url):
            continue
        if any(name.split("/")[-1].lower() in t.lower() for t in shorts_topics):
            continue
        seen_urls.add(url)
        result.append(_build_pitch_from_signal(
            title=f"{name}: {_compact_text(desc, 65)}" if desc else name,
            url=url,
            desc=desc or name,
            repo_name=extract_repo_name(url, name),
            implementation_preview=str(repo.get("implementation_preview") or ""),
            freshness_date=str(repo.get("freshness_date") or ""),
            proof_score=int(repo.get("proof_score") or 0),
            pillar=str(repo.get("pillar") or ""),
            format_type="hidden_mechanism_explainer",
            watch_hour_score=86 if int(repo.get("stars") or 0) >= 500 else 78,
        ))

    for story in list(rss_stories or []) + list(hn_stories or []):
        title = str(story.get("title") or "").strip()
        url = str(story.get("proof_source_url") or story.get("url") or "").strip()
        desc = str(story.get("description") or title).strip()
        if not title or not url.startswith("https://") or url in seen_urls:
            continue
        if not topic(f"{title} {desc}"):
            continue
        if is_vaporware_or_rumor(title, desc, url):
            continue
        seen_urls.add(url)
        repo_name = extract_repo_name(url, str(story.get("repo_name") or ""))
        result.append(_build_pitch_from_signal(
            title=_compact_text(title, 88),
            url=url,
            desc=desc,
            repo_name=repo_name,
            implementation_preview=str(story.get("implementation_preview") or ""),
            freshness_date=str(story.get("freshness_date") or ""),
            proof_score=int(story.get("proof_score") or 0),
            pillar=str(story.get("pillar") or ""),
            format_type="systemic_shift_documentary" if not repo_name else "hidden_mechanism_explainer",
            watch_hour_score=84,
        ))

    return result[:24]


_TUTORIAL_LEAK_RE = re.compile(r"\b(?:zero_to_prod_build|step[- ]by[- ]step (?:setup|tutorial))\b", re.I)


def _sanitize_pitch(pitch: Dict[str, Any]) -> Dict[str, Any]:
    """Strip any tutorial leakage and ensure backward-compatible v2 fields are populated."""
    out = dict(pitch)
    if out.get("format_type") not in (
        "business_moat_breakdown",
        "hidden_mechanism_explainer",
        "industry_clash_showdown",
        "systemic_shift_documentary",
    ):
        out["format_type"] = "hidden_mechanism_explainer"
    for k in (
        "title", "paradox_hook", "open_loop_question", "unspoken_catch",
        "thumbnail_metric", "thumbnail_circled_word", "hook", "why_watch",
        "key_takeaway", "implementation_preview",
    ):
        out[k] = _TUTORIAL_LEAK_RE.sub("", str(out.get(k) or "")).strip()
    out["act_outline"] = [
        _TUTORIAL_LEAK_RE.sub("", str(a or "")).strip() or f"Act {i + 1}"
        for i, a in enumerate((out.get("act_outline") or [])[:6])
    ]
    while len(out["act_outline"]) < 6:
        out["act_outline"].append(f"Act {len(out['act_outline']) + 1}")
    # Mirror backward-compatible v2 contract fields
    source_urls = [u for u in (out.get("source_urls") or []) if u]
    if not out.get("proof_source_url") and source_urls:
        out["proof_source_url"] = source_urls[0]
    if not out.get("repo_name"):
        out["repo_name"] = extract_repo_name(str(out.get("proof_source_url") or ""))
    if not out.get("hook"):
        out["hook"] = out.get("paradox_hook") or ""
    if not out.get("why_watch"):
        out["why_watch"] = out.get("open_loop_question") or ""
    if not out.get("key_takeaway"):
        out["key_takeaway"] = out.get("implementation_preview") or out.get("unspoken_catch") or ""
    if not out.get("pillar"):
        out["pillar"] = classify_content_pillar(
            f"{out.get('title', '')} {out.get('paradox_hook', '')}",
            str(out.get("proof_source_url") or ""),
        )
    return out


def apply_proof_ready_gate(
    pitch: Dict[str, Any],
    signal_by_url: Dict[str, Dict[str, Any]],
    *,
    verify_cache: Dict[str, Dict[str, Any]],
    verify_urls: bool = True,
    http_fn=None,
) -> Tuple[bool, Optional[str], Dict[str, Any]]:
    """
    Hard Proof-Ready Gate. Returns (accepted, reject_reason, enriched_pitch).
    Every pitch MUST pass:
      1. Not rumor/vaporware/generic essay
      2. Reachable HTTP-200 primary source URL (`proof_source_url`)
      3. Freshness score (last 30d, or evergreen official doc with reproducible command)
      4. Concrete extracted proof (command, code, benchmark, release, or repo capability)
    """
    out = _sanitize_pitch(pitch)
    title = str(out.get("title") or "").strip()
    url = str(out.get("proof_source_url") or "").strip()
    if not url.startswith("https://"):
        return False, "missing_https_source", out

    sig = signal_by_url.get(url) or {}
    desc = str(sig.get("description") or out.get("paradox_hook") or "")
    rumor = is_vaporware_or_rumor(title, desc, url)
    if rumor:
        return False, rumor, out

    evergreen = bool(sig.get("evergreen"))
    stars = int(sig.get("stars") or 0)
    hn_points = int(sig.get("score") or 0) if str(sig.get("source_type") or "").startswith(("hacker_news", "show_hn")) else 0
    license_name = str(sig.get("license") or "")
    fresh_date = str(out.get("freshness_date") or sig.get("freshness_date") or "").strip()
    impl_preview = str(out.get("implementation_preview") or sig.get("implementation_preview") or "").strip()
    proof_kind = str(sig.get("proof_kind") or "none")
    has_proof = bool(sig.get("has_proof") or (impl_preview and proof_kind != "none"))

    http_status = int(sig.get("http_status") or 0)
    if verify_urls:
        if url not in verify_cache:
            verify_cache[url] = verify_primary_source(
                url,
                timeout=5.0,
                http_fn=http_fn,
                fallback_desc=desc,
                stars=stars,
                license_name=license_name,
            )
        check = verify_cache[url]
        http_status = int(check.get("http_status") or 0)
        if not check.get("ok") or http_status != 200:
            return False, str(check.get("reason") or f"http_{http_status}"), out
        # Prefer verified canonical URL & freshly extracted proof/date
        if check.get("url"):
            out["proof_source_url"] = str(check["url"])
        if check.get("repo_name") and not out.get("repo_name"):
            out["repo_name"] = str(check["repo_name"])
        if not fresh_date and check.get("freshness_date"):
            fresh_date = str(check["freshness_date"])
        if check.get("has_proof"):
            if not has_proof or check.get("proof_kind") in ("command", "code", "benchmark"):
                impl_preview = str(check.get("implementation_preview") or impl_preview)
                proof_kind = str(check.get("proof_kind") or proof_kind)
                has_proof = True
    elif http_status == 0:
        http_status = 200

    # Require concrete proof
    if not has_proof or not impl_preview:
        extracted = extract_concrete_proof(desc, url=url, fallback_desc=desc, license_name=license_name, stars=stars)
        if not extracted.get("has_proof"):
            return False, "missing_concrete_proof", out
        impl_preview = str(extracted["implementation_preview"])
        proof_kind = str(extracted["proof_kind"])

    has_command = proof_kind in ("command", "code")
    fresh_score, fresh_label = compute_freshness_score(fresh_date, evergreen=evergreen, has_command=has_command)
    if fresh_score <= 0.0:
        return False, f"freshness_{fresh_label}", out

    proof_score = compute_proof_score(
        http_status=http_status,
        url=out["proof_source_url"],
        freshness_score=fresh_score,
        proof_kind=proof_kind,
        stars=stars,
        hn_points=hn_points,
    )
    out["implementation_preview"] = impl_preview[:160]
    if not out.get("key_takeaway") or out.get("key_takeaway") == out.get("unspoken_catch"):
        out["key_takeaway"] = out["implementation_preview"]
    out["freshness_date"] = parse_date_iso(fresh_date) or fresh_date
    out["proof_score"] = proof_score
    out["pillar"] = classify_content_pillar(f"{title} {desc}", out["proof_source_url"])
    if not out.get("why_now"):
        fresh_tag = out["freshness_date"] or "evergreen"
        out["why_now"] = f"{out['pillar']} • Verified ({fresh_tag})"
    return True, None, out


def _prefetch_verifications(
    urls: List[str],
    signal_by_url: Dict[str, Dict[str, Any]],
    *,
    http_fn=None,
) -> Dict[str, Dict[str, Any]]:
    """Pre-verify candidate primary source URLs concurrently so the proof gate stays fast."""
    unique_urls = list(dict.fromkeys(u for u in urls if u and u.startswith("https://")))[:28]
    if not unique_urls:
        return {}

    def _probe(u: str) -> Tuple[str, Dict[str, Any]]:
        sig = signal_by_url.get(u) or {}
        return u, verify_primary_source(
            u,
            timeout=5.0,
            http_fn=http_fn,
            fallback_desc=str(sig.get("description") or ""),
            stars=int(sig.get("stars") or 0),
            license_name=str(sig.get("license") or ""),
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(_probe, unique_urls))


def _persist_longform_result(sb: Any, result: Dict[str, Any]) -> None:
    """Persist longform_scout into yt_strategy_runs, inserting a row if the table is empty."""
    row = None
    try:
        latest = (
            sb.table("yt_strategy_runs")
            .select("id, raw_brief")
            .order("created_at", desc=True)
            .limit(1)
            .maybe_single()
            .execute()
        )
        data = getattr(latest, "data", None)
        if isinstance(data, dict):
            row = data
        elif isinstance(data, list) and data and isinstance(data[0], dict):
            row = data[0]
    except Exception:
        row = None

    if row and row.get("id"):
        brief = dict(row.get("raw_brief") or {})
        brief["longform_scout"] = result
        sb.table("yt_strategy_runs").update({"raw_brief": brief}).eq("id", row["id"]).execute()
    else:
        sb.table("yt_strategy_runs").insert({
            "summary_diagnosis": "Initial long-form trend scout run.",
            "raw_brief": {"longform_scout": result},
        }).execute()


def scout_longform_trends(
    sb: Any = None,
    topic_hint: str = "",
    persist_to_supabase: bool = True,
    *,
    verify_urls: bool = True,
    skip_llm: bool = False,
    target_count: int = 8,
    http_fn=None,
) -> Dict[str, Any]:
    """
    Pull live GitHub Trending/high-velocity repos, HN top/Show HN, official changelogs/blogs,
    and evergreen docs in parallel, apply the hard Proof-Ready Gate, weight by winning niches,
    and return ranked proof-verified pitches.
    """
    # Fetch all independent live sources concurrently with tight timeouts
    with ThreadPoolExecutor(max_workers=4) as pool:
        f_gh = pool.submit(fetch_github_trending_repos, 12, 6)
        f_hn = pool.submit(fetch_hacker_news_top, 15, 6)
        f_rss = pool.submit(fetch_general_tech_feeds, 24, 6)
        f_guides = pool.submit(lambda: list(evergreen_candidates()) if skip_llm else [])
        gh_repos = f_gh.result()
        hn_stories = f_hn.result()
        rss_stories = f_rss.result()
        doc_guides = f_guides.result()

    from worker.topic_dedup import build_covered_ledger, check_topic_uniqueness, add_candidate_to_ledger

    rows: List[Dict[str, Any]] = []
    if sb is not None:
        rows = (
            sb.table("yt_video_insights")
            .select("title,duration_sec,views,engaged_views,avg_view_percentage,estimated_minutes_watched")
            .order("published_at", desc=True)
            .limit(100)
            .execute()
            .data
            or []
        )
    profile = performance(rows, longform=True)
    shorts = performance(rows)
    shorts_topics = shorts["examples"]
    ledger = (
        build_covered_ledger(sb, include_live_youtube=False)
        if sb is not None
        else {"items": [], "covered_entities": []}
    )

    videos: List[Dict[str, Any]] = []
    if sb is not None and not skip_llm:
        try:
            from worker.trend_strategist import fetch_youtube_breakout_shorts

            queries = discovery_queries(profile if profile["measured"] else shorts, datetime.now(timezone.utc).toordinal())
            videos = fetch_youtube_breakout_shorts(sb, queries, longform=True)
        except Exception as exc:
            print(f"[LongformScout] YouTube breakouts skipped: {exc}")

    documents: List[Dict[str, Any]] = []
    examples: List[Dict[str, Any]] = []
    try:
        from worker.story_examples import verified_examples

        documents, examples = verified_examples(longform=True)
    except Exception as exc:
        print(f"[LongformScout] story_examples skipped ({type(exc).__name__}): {exc}")

    guide_signals = [
        {
            "title": g["topic_title"],
            "description": g["angle_brief"],
            "url": g["proof_source_url"],
            "proof_source_url": g["proof_source_url"],
            "implementation_preview": g.get("implementation_preview") or "",
            "freshness_date": g.get("freshness_date") or "",
            "evergreen": True,
            "pillar": g.get("pillar") or "Practical Dev Tutorials",
            "proof_kind": "command",
            "has_proof": True,
            "source_type": "official_docs",
            "score": 70,
        }
        for g in doc_guides
    ]
    signals = gh_repos + rss_stories + hn_stories + guide_signals + videos[:10] + documents
    signal_by_url: Dict[str, Dict[str, Any]] = {}
    for sig in signals:
        u = str(sig.get("proof_source_url") or sig.get("url") or "").strip()
        if u and u not in signal_by_url:
            signal_by_url[u] = sig

    pitches: Optional[List[Dict[str, Any]]] = None
    model_used = "fallback_deterministic"

    if not skip_llm:
        prompt = (
            "You are a technical investigative video strategist for developers & AI engineers.\n"
            "Propose 8 distinct, proof-ready 5-to-6.5 minute explainer pitches across ONLY these 4 formats:\n"
            "- business_moat_breakdown\n"
            "- hidden_mechanism_explainer\n"
            "- industry_clash_showdown\n"
            "- systemic_shift_documentary\n\n"
            "Weight topics toward these winning niches:\n"
            "- Open-Source AI Tools (35%)\n"
            "- Practical Dev Tutorials / Debugging Workflows (25%)\n"
            "- AI Agent Engineering (20%)\n"
            "- Cloud & DevOps (15%)\n"
            "- Verified Dev News (5%)\n"
            "NO rumors, NO vaporware, NO unverified model version numbers, NO generic essays without code/repo/release proof.\n"
            "Use YouTube only as a demand signal. Cite an exact supplied non-video source URL.\n"
            "No unsupported quantities anywhere. Name a real repo, tool, runtime, outage, or release.\n"
            f"Optional user topic hint: {topic_hint or '(none)'}\n\n"
            f"GitHub High-Velocity Repos (with README snippets): {json.dumps(gh_repos[:8], ensure_ascii=False)}\n\n"
            f"Official Changelogs & Engineering Blogs: {json.dumps(rss_stories[:12], ensure_ascii=False)}\n\n"
            f"Hacker News Top / Show HN: {json.dumps(hn_stories[:10], ensure_ascii=False)}\n\n"
            f"Same-format measured results (empty means cold start): {json.dumps(profile)}\n"
            f"Shorts audience interests for inspiration only: {json.dumps(shorts_topics)}\n"
            f"Already covered, avoid repeats: {json.dumps([x['title'] for x in ledger['items'][:45]])}\n"
            f"Recent 4-20 minute videos, demand proxies only: {json.dumps(videos[:10])}\n"
            "Return strict JSON matching schema: {\"pitches\": [...]}.\n"
            "Each pitch MUST have: title, format_type, target_duration_min (5-7), watch_hour_score (1-100), "
            "paradox_hook, open_loop_question, unspoken_catch, thumbnail_metric (2-3 words max), "
            "thumbnail_circled_word (1-2 uppercase words), act_outline (EXACTLY 6 story acts), source_urls, "
            "related_shorts_topics, proof_source_url, implementation_preview, pillar."
        )
        try:
            parsed = call_with_fallback(
                role="story_writer",
                system_instruction="You are a proof-first developer video strategist. Return strict JSON matching the schema.",
                user_input=prompt,
                schema_cls=LongformScoutOutput,
                timeout_sec=45.0,
            )
            if isinstance(parsed, LongformScoutOutput):
                pitches = [p.model_dump() for p in parsed.pitches]
                model_used = "story_writer"
        except Exception as exc:
            print(f"[LongformScout] LLM scoring fallback triggered: {type(exc).__name__}: {exc}")

    guide_pitches = [
        _build_pitch_from_signal(
            title=g["topic_title"],
            url=g["proof_source_url"],
            desc=g["angle_brief"],
            implementation_preview=str(g.get("implementation_preview") or ""),
            freshness_date=str(g.get("freshness_date") or ""),
            pillar=str(g.get("pillar") or "Practical Dev Tutorials"),
            format_type="hidden_mechanism_explainer",
            watch_hour_score=72,
        )
        for g in doc_guides
    ]

    fallback_pool = _fallback_pitches(gh_repos, hn_stories, shorts_topics, rss_stories=rss_stories)
    all_candidates = list(pitches or []) + list(examples) + fallback_pool + guide_pitches
    fetched_count = len(all_candidates)

    ranked = list(ranked_candidates(all_candidates, signals, profile))
    after_filter_count = len(ranked)

    # Build ordered unique candidate pool (ranked first, then fallback/examples/guides)
    ordered_pool: List[Tuple[int, Dict[str, Any]]] = []
    for _group, score, urls, data in sorted(ranked, key=lambda row: -row[1]):
        ordered_pool.append((score, {**data, "source_urls": urls, "watch_hour_score": score}))
    for cand in list(fallback_pool) + list(examples) + guide_pitches:
        ordered_pool.append((int(cand.get("watch_hour_score") or 75), cand))

    # Concurrent HTTP-200 + proof verification cache
    candidate_urls = [
        str(c.get("proof_source_url") or (c.get("source_urls") or [""])[0] or "")
        for _, c in ordered_pool
    ]
    verify_cache = (
        _prefetch_verifications(candidate_urls, signal_by_url, http_fn=http_fn)
        if verify_urls
        else {}
    )

    verified_pool: List[Dict[str, Any]] = []
    used_urls: set[str] = set()
    rejected_reasons: Counter[str] = Counter()
    after_dedupe_count = 0

    for _score, raw_cand in ordered_pool:
        cand_url = str(raw_cand.get("proof_source_url") or (raw_cand.get("source_urls") or [""])[0] or "").strip()
        if not cand_url or cand_url in used_urls:
            continue
        ok, reason, enriched = apply_proof_ready_gate(
            raw_cand,
            signal_by_url,
            verify_cache=verify_cache,
            verify_urls=verify_urls,
            http_fn=http_fn,
        )
        if not ok:
            rejected_reasons[reason or "proof_gate_rejected"] += 1
            continue
        if check_topic_uniqueness(enriched, ledger)["is_duplicate"]:
            rejected_reasons["duplicate_topic"] += 1
            continue
        after_dedupe_count += 1
        add_candidate_to_ledger(ledger, enriched)
        used_urls.add(cand_url)
        used_urls.add(enriched["proof_source_url"])
        verified_pool.append(enriched)
        if len(verified_pool) >= max(target_count * 2, 16):
            break

    selected = allocate_by_pillar_weights(verified_pool, target=target_count, score_key="proof_score")
    pillar_dist = dict(Counter(p.get("pillar") or "Verified Dev News" for p in selected))

    print(
        f"[LongformScout] fetched_count={fetched_count} (signals={len(signals)}) "
        f"-> after_filter={after_filter_count} -> proof_verified={len(verified_pool)} "
        f"-> after_dedupe={after_dedupe_count} -> returned_count={len(selected)} "
        f"rejected={dict(rejected_reasons)}"
    )
    if not pitches and selected:
        model_used = "fallback_deterministic"
    if not selected:
        raise RuntimeError("No proof-verified long-form pitches. Keeping previous recommendations.")

    result = {
        "ranking_version": 5,
        "longform_evidence": profile,
        "youtube_breakouts": videos[:10],
        "scouted_at": datetime.now(timezone.utc).isoformat(),
        "model_used": model_used,
        "pillar_weights": CONTENT_PILLAR_WEIGHTS,
        "pillar_distribution": pillar_dist,
        "rejected_reasons_count": dict(rejected_reasons),
        "funnel_stats": {
            "fetched_count": fetched_count,
            "after_filter": after_filter_count,
            "after_proof_gate": len(verified_pool),
            "after_dedupe": after_dedupe_count,
            "returned_count": len(selected),
        },
        "signals_count": {
            "rss": len(rss_stories),
            "github": len(gh_repos),
            "hacker_news": len(hn_stories),
            "guides": len(doc_guides),
            "shorts": len(shorts_topics),
        },
        "pitches": selected,
    }

    if persist_to_supabase and sb is not None:
        try:
            _persist_longform_result(sb, result)
        except Exception as db_exc:
            raise RuntimeError("Could not save long-form recommendations") from db_exc

    return result


def run_dry_run(top: int = 5, topic_hint: str = "") -> Dict[str, Any]:
    """Fetch live sources and return top proof-verified pitches without Supabase or API secrets."""
    return scout_longform_trends(
        sb=None,
        topic_hint=topic_hint,
        persist_to_supabase=False,
        verify_urls=True,
        skip_llm=True,
        target_count=max(1, min(top, 12)),
    )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="FetchUp Long-Form Trend Scout v2")
    parser.add_argument("--dry-run", action="store_true", help="Fetch live proof-verified pitches without Supabase or secrets")
    parser.add_argument("--topic-hint", default="", help="Optional topic focus hint")
    parser.add_argument("--top", type=int, default=5, help="Number of top pitches to print (default: 5)")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    if args.dry_run:
        res = run_dry_run(top=args.top, topic_hint=args.topic_hint)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        print(f"\nTop {len(res['pitches'])} Proof-Verified Pitches ({res['scouted_at']})")
        print(f"Signals: {res['signals_count']} | Pillars: {res['pillar_distribution']}")
        if res.get("rejected_reasons_count"):
            print(f"Rejected by Proof Gate: {res['rejected_reasons_count']}")
        print("-" * 72)
        for idx, p in enumerate(res["pitches"], start=1):
            print(
                f"{idx}. [{p.get('pillar')}] {p.get('title')}\n"
                f"   Proof Score: {p.get('proof_score')}/100 | Freshness: {p.get('freshness_date') or 'evergreen'}\n"
                f"   Source: {p.get('proof_source_url')}"
                + (f" ({p.get('repo_name')})" if p.get("repo_name") else "")
                + f"\n   Preview: {p.get('implementation_preview')}\n"
                f"   Hook: {p.get('hook')}\n"
            )
        return 0

    from worker.config import get_supabase_admin

    sb = get_supabase_admin()
    res = scout_longform_trends(sb=sb, topic_hint=args.topic_hint, persist_to_supabase=True, target_count=max(6, args.top))
    print(json.dumps({"ok": True, "returned": len(res["pitches"]), "model_used": res["model_used"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
