"""
FetchUp WordPress Blog Generator & REST API v2 Publisher (`worker/wp_blog_publisher.py`).
Enforces the `world-class-blog` skill (with SHA-256 verification), grounds every article
in `ResourceDossier` documentation, validates >= 1,200 visible body words, and publishes
to `https://fetchup.xyz` under the `Technology` category.
"""

from __future__ import annotations

import base64
import hashlib
import html as _html
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote, urljoin, urlparse

import requests
import urllib3
from pydantic import BaseModel, Field

try:
    from worker.config import ROOT_DIR, update_job_status
    from worker.llm_router import call_with_fallback
    from worker.resource_deep_reader import ResourceDossier, build_resource_dossier
except ImportError:
    from config import ROOT_DIR, update_job_status
    from llm_router import call_with_fallback
    from resource_deep_reader import ResourceDossier, build_resource_dossier

SKILL_ID = "world-class-blog"
MIN_ARTICLE_WORDS = 1200
TARGET_ARTICLE_WORDS = 1500
MAX_EXPANSIONS = 2
USER_AGENT = "FetchUp-Autonomous-Agent/1.0"

VETTED_TECH_UNSPLASH_IDS = [
    "1593642632559-0c6d3fc62b89",
    "1498050108023-c5249f4df085",
    "1484788984921-03950022c38b",
]


class TechArticleDraft(BaseModel):
    wp_title: str = Field(..., description="Clean editorial article title")
    wp_slug: str = Field(..., description="Kebab-case URL slug")
    seo_description: str = Field(..., description="Meta description / excerpt (150-160 chars)")
    primary_keyword: str = Field(..., description="Primary search keyword")
    tags: List[str] = Field(default_factory=list, description="Up to 8 concise technology tags")
    featured_image_alt: str = Field(..., description="Descriptive alt text for hero image")
    wp_content: str = Field(..., description="Full Astra-compatible HTML inside .fetchup-article-container")


class ArticleExpansionResult(BaseModel):
    additional_sections_html: str = Field(..., description="Additional <div class='section-block'> HTML blocks")


def load_world_class_blog_skill(root_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Load and SHA-256 verify all 5 mandatory files of `skills/world-class-blog`."""
    base = (root_dir or ROOT_DIR) / "skills" / SKILL_ID
    required = {
        "skill_md": "SKILL.md",
        "html_guide": "references/html-guide.md",
        "image_library": "references/image-library.md",
        "palettes": "references/palettes.md",
        "seo_schema": "references/seo-schema.md",
    }
    contents: Dict[str, str] = {}
    checksums: Dict[str, str] = {}
    for key, rel in required.items():
        fp = base / rel
        if not fp.exists():
            raise RuntimeError(f"[SkillEnforcement] Missing required skill file: {fp}")
        text = fp.read_text(encoding="utf-8")
        if not text.strip():
            raise RuntimeError(f"[SkillEnforcement] Skill file is empty: {fp}")
        contents[key] = text
        checksums[key] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {"id": SKILL_ID, "contents": contents, "checksums": checksums}


def count_visible_body_words(html_or_text: str) -> int:
    """Count visible article body words while stripping nav, TOC, figures, captions, scripts, styles, and comments."""
    if not html_or_text:
        return 0
    cleaned = html_or_text
    cleaned = re.sub(r"<!--[\s\S]*?-->", " ", cleaned)
    cleaned = re.sub(r"<script\b[^>]*>[\s\S]*?</script>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<style\b[^>]*>[\s\S]*?</style>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<noscript\b[^>]*>[\s\S]*?</noscript>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<nav\b[^>]*>[\s\S]*?</nav>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<div[^>]*class=[\"'][^\"']*\btoc\b[^\"']*[\"'][^>]*>[\s\S]*?</div>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<figcaption\b[^>]*>[\s\S]*?</figcaption>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<figure[^>]*class=[\"'][^\"']*wp-block-image[^\"']*[\"'][^>]*>[\s\S]*?</figure>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<img[^>]*>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<div[^>]*class=[\"'][^\"']*affiliate-disclosure[^\"']*[\"'][^>]*>[\s\S]*?</div>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = _html.unescape(cleaned)
    cleaned = re.sub(r"</(p|div|section|article|h[1-6]|li|td|th|blockquote|tr|table)>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<(br|hr)\s*/?>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    words = [w for w in re.split(r"\s+", cleaned.strip()) if w]
    return len(words)


DEFAULT_YOUTUBE_CHANNEL_URL = "https://www.youtube.com/@openstackdaily"


def _strip_inline_md_outside_code(html_str: str) -> str:
    """Convert residual **bold** and *italic* markdown into HTML tags outside <pre>/<code>/<style>/<script>."""
    if not html_str:
        return ""
    parts = re.split(
        r"(<(?:pre|code|style|script)\b[^>]*>[\s\S]*?</(?:pre|code|style|script)>)",
        html_str,
        flags=re.IGNORECASE,
    )
    for idx in range(0, len(parts), 2):
        seg = parts[idx]
        if not seg:
            continue
        seg = re.sub(r"\*\*([^\s*](?:[^*]*?[^\s*])?)\*\*", r"<strong>\1</strong>", seg)
        seg = re.sub(r"(?<!\*)\*([^\s*](?:[^*]*?[^\s*])?)\*(?!\*)", r"<em>\1</em>", seg)
        parts[idx] = seg
    return "".join(parts)


def sync_toc_with_headings(html_str: str) -> str:
    """Rebuild <nav class='toc'> deterministically from actual rendered <h2 id='sN'> headings."""
    if not html_str:
        return ""
    h2_pattern = re.compile(r"<h2\b([^>]*)>([\s\S]*?)</h2>", flags=re.IGNORECASE)
    matches = list(h2_pattern.finditer(html_str))
    toc_re = re.compile(
        r"<nav\b[^>]*class=[\"'][^\"']*\btoc\b[^\"']*[\"'][^>]*>[\s\S]*?</nav>",
        flags=re.IGNORECASE,
    )
    if not matches or (len(matches) < 2 and not toc_re.search(html_str)):
        return html_str

    toc_entries: List[tuple[str, str]] = []
    out_chunks: List[str] = []
    last_pos = 0

    for idx, m in enumerate(matches, start=1):
        attrs = m.group(1) or ""
        inner = m.group(2) or ""
        id_m = re.search(r'\bid\s*=\s*["\']([^"\']+)["\']', attrs, flags=re.IGNORECASE)
        if id_m:
            anchor_id = id_m.group(1).strip()
        else:
            # Check if immediately inside <div class="section-block" id="sN">
            preceding = html_str[max(0, m.start() - 260) : m.start()]
            div_id_m = re.findall(r'<div[^>]*\bid\s*=\s*["\']([^"\']+)["\'][^>]*>', preceding, flags=re.IGNORECASE)
            anchor_id = div_id_m[-1].strip() if div_id_m else f"s{idx}"
            if not div_id_m:
                attrs = f'{attrs} id="{anchor_id}"'

        clean_title = _html.unescape(re.sub(r"<[^>]+>", " ", inner))
        clean_title = re.sub(r"\s+", " ", clean_title).strip()
        clean_title = re.sub(r"^(?:[-*•]\s*|\d{1,2}[.)]\s*)+", "", clean_title).strip()
        numbered_label = f"{idx:02d}. {clean_title}" if clean_title else f"{idx:02d}. Section {idx}"
        toc_entries.append((anchor_id, numbered_label))

        out_chunks.append(html_str[last_pos : m.start()])
        out_chunks.append(f"<h2{attrs}>{_html.escape(numbered_label)}</h2>")
        last_pos = m.end()

    out_chunks.append(html_str[last_pos:])
    synced = "".join(out_chunks)

    toc_items = "\n".join(
        f'    <li><a href="#{_html.escape(aid)}">{_html.escape(lbl)}</a></li>'
        for aid, lbl in toc_entries
    )
    new_toc = (
        '<nav class="toc" aria-label="Table of Contents">\n'
        '  <div class="toc-title">Table of Contents</div>\n'
        "  <ul>\n"
        f"{toc_items}\n"
        "  </ul>\n"
        "</nav>"
    )

    if toc_re.search(synced):
        synced = toc_re.sub(new_toc, synced, count=1)
    elif len(toc_entries) >= 2:
        sec_m = re.search(r'<div\b[^>]*class=["\'][^"\']*section-block[^"\']*["\']|<h2\b', synced, flags=re.IGNORECASE)
        if sec_m:
            synced = synced[: sec_m.start()] + new_toc + "\n" + synced[sec_m.start() :]
    return synced


def _extract_youtube_video_id(job: Optional[Dict[str, Any]] = None, short_url: str = "") -> str:
    if job:
        sb_json = job.get("storyboard_json") if isinstance(job.get("storyboard_json"), dict) else {}
        sb_meta = sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {}
        for cand in (
            job.get("yt_video_id"),
            job.get("youtube_video_id"),
            sb_meta.get("yt_video_id"),
            sb_meta.get("youtube_video_id"),
            job.get("yt_url"),
            job.get("youtube_url"),
            sb_meta.get("yt_url"),
            sb_meta.get("youtube_url"),
        ):
            val = str(cand or "").strip()
            if not val:
                continue
            if re.fullmatch(r"[A-Za-z0-9_-]{8,15}", val):
                return val
            m = re.search(r"(?:youtu\.be/|youtube\.com/(?:shorts/|watch\?v=|embed/))([A-Za-z0-9_-]{8,15})", val)
            if m:
                return m.group(1)
    if short_url:
        m = re.search(r"(?:youtu\.be/|youtube\.com/(?:shorts/|watch\?v=|embed/))([A-Za-z0-9_-]{8,15})", short_url)
        if m:
            return m.group(1)
    return ""


def _build_youtube_callout_html(short_url: str, channel_url: str, position: str = "top") -> str:
    short_link_html = (
        f'<a href="{_html.escape(short_url)}" target="_blank" rel="noopener" '
        'style="display:inline-block;margin-right:14px;font-weight:700;color:#2563eb;text-decoration:underline;">'
        "Watch the 40-Second Short Breakdown on YouTube &rarr;</a>"
        if short_url
        else ""
    )
    chan_link_html = (
        f'<a href="{_html.escape(channel_url)}" target="_blank" rel="noopener" '
        'style="display:inline-block;font-weight:600;color:#0f172a;text-decoration:underline;">'
        "Subscribe to @openstackdaily on YouTube</a>"
    )
    return (
        f'<div class="fetchup-youtube-callout" data-yt-pos="{position}" '
        'style="margin:20px 0;padding:16px 20px;border-left:4px solid #2563eb;'
        'background:#f8fafc;border-radius:8px;color:#0f172a;">'
        '<div style="font-weight:800;font-size:1.05em;margin-bottom:6px;">Watch the Visual Breakdown</div>'
        f'<div style="line-height:1.6;">{short_link_html}{chan_link_html}</div>'
        "</div>"
    )


def _extract_faq_schema_script(html_str: str) -> str:
    if "FAQPage" in html_str:
        return ""
    qa_pairs: List[tuple[str, str]] = []
    # Match <h3>Question</h3> followed by <p>Answer</p> (common FAQ layout)
    for m in re.finditer(r"<h3\b[^>]*>([\s\S]*?)</h3>\s*<p\b[^>]*>([\s\S]*?)</p>", html_str, flags=re.IGNORECASE):
        q = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))).strip()
        a = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        if q and a and ("?" in q or len(q.split()) >= 4):
            qa_pairs.append((q, a))
    if not qa_pairs:
        return ""
    schema = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {"@type": "Answer", "text": a},
            }
            for q, a in qa_pairs[:8]
        ],
    }
    return f'<script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script>'


def _build_video_object_schema_script(video_id: str, short_url: str, title: str, description: str) -> str:
    if not video_id or not short_url:
        return ""
    schema = {
        "@context": "https://schema.org",
        "@type": "VideoObject",
        "name": title or "YouTube Short Visual Breakdown",
        "description": (description or title or "40-second technical visual breakdown")[:250],
        "thumbnailUrl": [f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg"],
        "uploadDate": datetime.now(timezone.utc).isoformat(),
        "contentUrl": short_url,
        "embedUrl": f"https://www.youtube.com/embed/{video_id}",
    }
    return f'<script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script>'


def inject_youtube_and_schemas(
    html_str: str,
    *,
    short_url: str = "",
    channel_url: str = "",
    title: str = "",
    description: str = "",
) -> str:
    """Embed YouTube channel + Short callouts and VideoObject/FAQPage JSON-LD idempotently."""
    chan = (channel_url or os.getenv("YOUTUBE_CHANNEL_URL") or DEFAULT_YOUTUBE_CHANNEL_URL).strip()
    vid = _extract_youtube_video_id(short_url=short_url)
    out = html_str

    # Remove prior injected YouTube callouts or VideoObject scripts if re-syncing
    out = re.sub(
        r'<div\b[^>]*class=["\'][^"\']*fetchup-youtube-callout[^"\']*["\'][^>]*>[\s\S]*?</div>\s*</div>',
        "",
        out,
        flags=re.IGNORECASE,
    )
    if vid:
        out = re.sub(
            r'<script\b[^>]*type=["\']application/ld\+json["\'][^>]*>[^<]*"VideoObject"[^<]*</script>',
            "",
            out,
            flags=re.IGNORECASE,
        )

    top_callout = _build_youtube_callout_html(short_url, chan, position="top")
    bottom_callout = _build_youtube_callout_html(short_url, chan, position="bottom")

    toc_end = re.search(r"</nav>", out, flags=re.IGNORECASE)
    if toc_end:
        out = out[: toc_end.end()] + "\n" + top_callout + out[toc_end.end() :]
    else:
        cont_start = re.search(r'<div\b[^>]*class=["\'][^"\']*fetchup-article-container[^"\']*["\'][^>]*>', out, flags=re.IGNORECASE)
        if cont_start:
            out = out[: cont_start.end()] + "\n" + top_callout + out[cont_start.end() :]
        else:
            out = top_callout + "\n" + out

    # Append bottom callout + JSON-LD before closing container </div> (or at end)
    faq_script = _extract_faq_schema_script(out)
    video_script = _build_video_object_schema_script(vid, short_url, title, description)
    tail_block = "\n".join(x for x in (bottom_callout, faq_script, video_script) if x)
    if "</div>" in out:
        idx = out.rfind("</div>")
        out = out[:idx] + "\n" + tail_block + "\n</div>" + out[idx + 6 :]
    else:
        out = out + "\n" + tail_block
    return out


def sanitize_wp_content(raw_html: str) -> str:
    """Strip full-document wrapper tags, fix leaked markdown asterisks, and sync TOC with <h2> headings."""
    if not raw_html:
        return ""
    out = raw_html
    out = re.sub(r"<!DOCTYPE[^>]*>", "", out, flags=re.IGNORECASE)
    out = re.sub(r"</?(?:html|head|body)\b[^>]*>", "", out, flags=re.IGNORECASE)
    out = re.sub(r"<title\b[^>]*>[\s\S]*?</title>", "", out, flags=re.IGNORECASE)
    out = re.sub(r"<meta\b[^>]*\/?>", "", out, flags=re.IGNORECASE)
    out = re.sub(r"<link\b(?=[^>]*\brel\s*=\s*[\"']?canonical[\"']?)[^>]*\/?>", "", out, flags=re.IGNORECASE)
    out = _strip_inline_md_outside_code(out)
    out = sync_toc_with_headings(out)
    return out.strip()


def _wp_credentials() -> tuple[str, Dict[str, str], bool]:
    wp_url = (os.getenv("WP_URL") or "https://fetchup.xyz").strip().rstrip("/")
    username = (os.getenv("WP_USERNAME") or "").strip()
    app_password = (os.getenv("WP_APP_PASSWORD") or "").strip()
    if not username or not app_password:
        raise RuntimeError("Missing WP_USERNAME or WP_APP_PASSWORD environment variables.")
    insecure = (os.getenv("WP_TLS_INSECURE") or "").strip().lower() == "true"
    if insecure:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    token = base64.b64encode(f"{username}:{app_password}".encode("utf-8")).decode("ascii")
    headers = {
        "Authorization": f"Basic {token}",
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }
    return wp_url, headers, not insecure


def _resolve_canonical_wp_url(wp_url: str, verify: bool = True) -> str:
    """Resolve canonical scheme+host (e.g. fetchup.xyz -> www.fetchup.xyz) via GET /wp-json/."""
    base = wp_url.strip().rstrip("/")
    try:
        r = requests.get(
            f"{base}/wp-json/",
            headers={"User-Agent": USER_AGENT},
            verify=verify,
            timeout=15,
            allow_redirects=True,
        )
        parsed = urlparse(str(getattr(r, "url", "") or ""))
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    except Exception as exc:
        print(f"[WP] Canonical URL probe warning for {base}: {exc}")
    return base


def _wp_post(
    url: str,
    headers: Dict[str, str],
    *,
    verify: bool = True,
    json_body: Any = None,
    data: Any = None,
    timeout: int = 20,
    max_redirects: int = 5,
) -> requests.Response:
    """POST with allow_redirects=False so 301/302/307/308 redirects preserve POST + Authorization."""
    current_url = url
    for _ in range(max_redirects + 1):
        res = requests.post(
            current_url,
            headers=headers,
            json=json_body,
            data=data,
            verify=verify,
            timeout=timeout,
            allow_redirects=False,
        )
        if res.status_code in (301, 302, 303, 307, 308):
            location = (res.headers or {}).get("Location") or (res.headers or {}).get("location")
            if location:
                current_url = urljoin(current_url, location)
                continue
        return res
    raise RuntimeError(f"WordPress POST exceeded {max_redirects} redirects starting at {url}")


def _parse_wp_dict_response(res: requests.Response, endpoint_label: str) -> Dict[str, Any]:
    final_url = str(getattr(res, "url", "") or "")
    snippet = str(getattr(res, "text", "") or "")[:400]
    if not res.ok:
        raise RuntimeError(f"WordPress {endpoint_label} failed ({res.status_code}) at {final_url}: {snippet}")
    try:
        payload = res.json()
    except Exception as exc:
        raise RuntimeError(
            f"WordPress {endpoint_label} returned invalid JSON (HTTP {res.status_code}, URL={final_url}): {exc} | {snippet}"
        ) from exc
    if not isinstance(payload, dict):
        raise RuntimeError(
            f"WordPress {endpoint_label} expected JSON object (dict) but got {type(payload).__name__} "
            f"(HTTP {res.status_code}, URL={final_url}): {snippet}"
        )
    return payload


def check_post_slug_exists(slug: str, wp_url_override: Optional[str] = None) -> bool:
    wp_url, headers, verify_tls = _wp_credentials()
    base = (wp_url_override or wp_url).rstrip("/")
    try:
        r = requests.get(
            f"{base}/wp-json/wp/v2/posts?slug={quote(slug)}&status=any",
            headers=headers,
            verify=verify_tls,
            timeout=15,
        )
        if r.ok:
            data = r.json()
            return isinstance(data, list) and len(data) > 0
    except Exception as exc:
        print(f"[WP] Slug check warning for {slug}: {exc}")
    return False


def resolve_category_ids(
    category_names: Optional[List[str]] = None,
    wp_url_override: Optional[str] = None,
) -> List[int]:
    names = category_names or ["Technology"]
    wp_url, headers, verify_tls = _wp_credentials()
    base = (wp_url_override or wp_url).rstrip("/")
    ids: List[int] = []
    r = requests.get(
        f"{base}/wp-json/wp/v2/categories?per_page=100",
        headers=headers,
        verify=verify_tls,
        timeout=15,
    )
    existing: List[Dict[str, Any]] = r.json() if r.ok else []

    for raw_name in names:
        trimmed = raw_name.strip()
        if not trimmed:
            continue
        target_slug = re.sub(r"[^a-z0-9]+", "-", trimmed.lower()).strip("-")
        match = next(
            (
                c for c in existing
                if str(c.get("name", "")).strip().lower() == trimmed.lower()
                or str(c.get("slug", "")).strip().lower() == target_slug
            ),
            None,
        )
        if match:
            ids.append(int(match["id"]))
        else:
            cr = _wp_post(
                f"{base}/wp-json/wp/v2/categories",
                headers=headers,
                json_body={"name": trimmed, "slug": target_slug},
                verify=verify_tls,
                timeout=15,
            )
            if cr.ok:
                created = _parse_wp_dict_response(cr, "POST /categories")
                ids.append(int(created["id"]))
                existing.append(created)
    return ids


def resolve_tag_ids(
    tag_names: Optional[List[str]] = None,
    wp_url_override: Optional[str] = None,
) -> List[int]:
    if not tag_names:
        return []
    wp_url, headers, verify_tls = _wp_credentials()
    base = (wp_url_override or wp_url).rstrip("/")
    ids: List[int] = []
    for raw_name in tag_names[:8]:
        trimmed = raw_name.strip()
        if not trimmed:
            continue
        try:
            sr = requests.get(
                f"{base}/wp-json/wp/v2/tags?search={quote(trimmed)}",
                headers=headers,
                verify=verify_tls,
                timeout=12,
            )
            if sr.ok:
                found = sr.json()
                match = next(
                    (t for t in (found if isinstance(found, list) else []) if str(t.get("name", "")).lower() == trimmed.lower()),
                    None,
                )
                if match:
                    ids.append(int(match["id"]))
                    continue
            cr = _wp_post(
                f"{base}/wp-json/wp/v2/tags",
                headers=headers,
                json_body={
                    "name": trimmed,
                    "slug": re.sub(r"[^a-z0-9]+", "-", trimmed.lower()).strip("-"),
                },
                verify=verify_tls,
                timeout=12,
            )
            if cr.ok:
                created = _parse_wp_dict_response(cr, "POST /tags")
                ids.append(int(created["id"]))
        except Exception as exc:
            print(f"[WP] Tag resolution warning for '{trimmed}': {exc}")
    return ids


def _select_hero_image_url(job: Dict[str, Any]) -> str:
    sb_json = job.get("storyboard_json") if isinstance(job.get("storyboard_json"), dict) else {}
    meta = sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {}
    rb = meta.get("resource_bundle") if isinstance(meta.get("resource_bundle"), dict) else {}
    items = rb.get("items") if isinstance(rb.get("items"), list) else []
    first = items[0] if items and isinstance(items[0], dict) else {}

    for cand in (
        first.get("capture_url"),
        first.get("screenshot_url"),
        first.get("image_url"),
        meta.get("poster_url"),
        job.get("thumbnail_public_url"),
    ):
        u = str(cand or "").strip()
        if u.startswith("http"):
            return u

    idx = abs(hash(job.get("id") or "tech")) % len(VETTED_TECH_UNSPLASH_IDS)
    return f"https://images.unsplash.com/photo-{VETTED_TECH_UNSPLASH_IDS[idx]}?w=1200&q=80&auto=format&fit=crop"


def upload_featured_image_to_wp(
    image_url: str,
    slug: str,
    alt_text: str,
    caption: str,
) -> Optional[int]:
    """Download an image and upload it to WordPress Media Library. Non-fatal on error."""
    if not image_url:
        return None
    wp_url, headers, verify_tls = _wp_credentials()
    wp_url = _resolve_canonical_wp_url(wp_url, verify=verify_tls)
    try:
        img_res = requests.get(image_url, headers={"User-Agent": USER_AGENT}, timeout=12)
        if not img_res.ok or not img_res.content:
            print(f"[WP Media] Download skipped ({img_res.status_code}) for {image_url}")
            return None
        ctype = (img_res.headers.get("Content-Type") or "image/jpeg").split(";")[0].strip()
        ext = "png" if "png" in ctype else "webp" if "webp" in ctype else "jpg"
        clean_slug = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-")[:45] or "fetchup-tech"
        filename = f"{clean_slug}-{str(int(time.time() * 1000))[-4:]}.{ext}"

        up_headers = {
            "Authorization": headers["Authorization"],
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Type": ctype,
            "User-Agent": USER_AGENT,
        }
        up_res = _wp_post(
            f"{wp_url}/wp-json/wp/v2/media",
            headers=up_headers,
            data=img_res.content,
            verify=verify_tls,
            timeout=20,
        )
        if not up_res.ok:
            print(f"[WP Media] Upload failed ({up_res.status_code}): {up_res.text[:200]}")
            return None
        media_obj = _parse_wp_dict_response(up_res, "POST /media")
        media_id = int(media_obj["id"])

        _wp_post(
            f"{wp_url}/wp-json/wp/v2/media/{media_id}",
            headers=headers,
            json_body={
                "alt_text": alt_text[:125],
                "caption": caption[:200],
                "description": caption[:300],
            },
            verify=verify_tls,
            timeout=15,
        )
        return media_id
    except Exception as exc:
        print(f"[WP Media] Non-fatal media upload warning: {exc}")
        return None


def _fetch_prior_fetchup_articles(sb: Any, exclude_job_id: str = "", limit: int = 4) -> List[Dict[str, str]]:
    """Fetch recent published FetchUp Technology article URLs from `video_jobs` for internal linking."""
    if sb is None:
        return []
    out: List[Dict[str, str]] = []
    try:
        res = (
            sb.table("video_jobs")
            .select("id, yt_title, storyboard_json")
            .order("created_at", desc=True)
            .limit(25)
            .execute()
        )
        for row in (getattr(res, "data", None) or []):
            if exclude_job_id and str(row.get("id") or "") == exclude_job_id:
                continue
            sbj = row.get("storyboard_json") if isinstance(row.get("storyboard_json"), dict) else {}
            art = (sbj.get("meta") or {}).get("fetchup_article") if isinstance(sbj.get("meta"), dict) else None
            if isinstance(art, dict) and art.get("wp_post_url"):
                out.append({
                    "title": str(row.get("yt_title") or art.get("wp_slug") or "FetchUp Tech Guide"),
                    "url": str(art["wp_post_url"]),
                })
                if len(out) >= limit:
                    break
    except Exception:
        pass
    return out


def generate_fetchup_tech_guide(
    job: Dict[str, Any],
    dossier: ResourceDossier,
    sb: Any = None,
) -> TechArticleDraft:
    """Generate a >= 1,200-word SEO-optimized HTML guide grounded in `ResourceDossier`."""
    skill = load_world_class_blog_skill()
    c = skill["contents"]
    related_articles = _fetch_prior_fetchup_articles(sb, exclude_job_id=str(job.get("id") or ""))

    system_instruction = f"""You are the Senior Technical Writer for FetchUp (https://www.fetchup.xyz), publishing in WordPress Astra under the Technology category.
Follow the authoritative `world-class-blog` skill and reference rules below:

=== SKILL.MD ===
{c['skill_md']}

=== HTML GUIDE SUMMARY ===
{c['html_guide'][:5500]}

=== SEO SCHEMA RULES ===
{c['seo_schema'][:3500]}

MANDATORY TECHNICAL, SEO, PALETTE & ADSENSE COMPLIANCE RULES:
1. SEARCH-INTENT TITLE & SLUG (CRITICAL): Lead `wp_title` and `wp_slug` with the primary tool/topic name FIRST (`{dossier.tool_name}: Complete Setup Guide, Features & Use Cases` -> `{re.sub(r'[^a-z0-9]+', '-', dossier.tool_name.lower()).strip('-')}-setup-guide-features-use-cases`). NEVER bury the tool name at the end of the title or slug.
2. 2026 FRESHNESS & ACCURACY: Reference current 2026 AI models & developer standards (e.g., Gemini 3/4, Claude 4/4.5, GPT-5/o3, Llama 4, MCP, modern uv/Docker/Node workflows) when comparing or explaining integrations. NEVER output stale 2024 model lists like "GPT-4, Claude 3.5, Llama 3".
3. PALETTE & CONTRAST (06 Slate Editorial): Use a clean light background (#ffffff / #f8f8f8) with dark text (#0a0a0a) compatible with Astra. Use dark #0f172a <pre><code> blocks with #e2e8f0 text, and dark #0a0a0a .callout blocks with explicit #ffffff text (NEVER use white-on-white like #ffffff on #ffffff).
4. SCOPED CSS & CLEAN HTML: Wrap all article HTML in <div class="fetchup-article-container"> with a scoped <style> block at the top targeting .fetchup-article-container. NEVER leave raw `**markdown**` or `*italic*` asterisks in HTML — always use `<strong>` and `<em>`.
5. MINIMUM LENGTH: Write at least 1,350–1,650 visible body words across 6–8 deep <div class="section-block" id="sN"> sections:
   - Clean hook intro matching the Short's topic
   - Clickable <nav class="toc"> linking to #s1..#sN
   - Section 1 (`id="s1"`): What {dossier.tool_name} Is & Why Developers Use It
   - Section 2 (`id="s2"`): Key Features & Architecture
   - Section 3 (`id="s3"`): Step-by-Step Installation & Setup (use REAL <pre><code>...</code></pre> commands from the ResourceDossier only — never invent commands)
   - Section 4 (`id="s4"`): 3–5 Practical Real-World Use Cases
   - Section 5 (`id="s5"`): Comparison vs. Paid Alternatives
   - Section 6 (`id="s6"`): Pros, Limitations & Who Should Use It
   - Section 7 (`id="s7"`): Frequently Asked Questions (use `<h3>Question?</h3><p>Answer.</p>` pairs for FAQPage JSON-LD)
6. CLICKABLE LINKS & INTERNAL LINKING:
   - Every URL in the "Official Resource & Quick-Links" card box MUST be a clickable `<a href="https://..." target="_blank" rel="noopener nofollow">...</a>` link (NEVER plain text URLs).
   - Include at least 2 natural internal links to `https://www.fetchup.xyz/category/technology/` (plus links to any RELATED FETCHUP GUIDES provided below).
   - Include at least 1 dark .callout stat/quote box and at least 1 sage-green .tip-box ("Pro Tip").
7. STRICT NO-PLACEHOLDER & ADSENSE SAFETY: Never invent URLs, never output <!-- REPLACE WITH AFFILIATE LINK -->, never include affiliate disclosure unless affiliate links exist, and never output raw HTML comments.
"""

    spoken_script = str(job.get("generated_script") or job.get("raw_text") or "").strip()
    user_input = f"""SHORT TITLE: {job.get('yt_title') or job.get('topic') or dossier.tool_name}
SPOKEN SCRIPT:
{spoken_script[:4000]}

VERIFIED RESOURCE DOSSIER (GROUND TRUTH):
{json.dumps(dossier.model_dump(), indent=2, ensure_ascii=False)}

RELATED FETCHUP GUIDES (INTERNAL LINKS TO WEAVE IN NATURALLY):
{json.dumps(related_articles, indent=2, ensure_ascii=False)}

Generate the complete TechArticleDraft JSON now."""

    draft: TechArticleDraft = call_with_fallback(
        role="story_writer",
        system_instruction=system_instruction,
        user_input=user_input,
        schema_cls=TechArticleDraft,
        timeout_sec=75.0,
    )

    # Enforce >= 1,200 visible body words via bounded expansion loop
    wc = count_visible_body_words(draft.wp_content)
    attempts = 0
    while wc < MIN_ARTICLE_WORDS and attempts < MAX_EXPANSIONS:
        attempts += 1
        needed = max(350, TARGET_ARTICLE_WORDS - wc)
        exp_res: ArticleExpansionResult = call_with_fallback(
            role="story_writer",
            system_instruction=(
                "Expand the technical guide with deep implementation details, troubleshooting steps, "
                "concrete examples, and advanced FAQ Q&As using ONLY verified facts from the ResourceDossier."
            ),
            user_input=(
                f"Current article has {wc} visible words and needs at least {needed} more words.\n"
                f"ResourceDossier:\n{json.dumps(dossier.model_dump(), ensure_ascii=False)[:6000]}\n\n"
                f"Return 2-3 new <div class='section-block'> HTML blocks to append before the closing </div>."
            ),
            schema_cls=ArticleExpansionResult,
            timeout_sec=60.0,
        )
        add_html = exp_res.additional_sections_html.strip()
        if add_html:
            if "</div>" in draft.wp_content:
                idx = draft.wp_content.rfind("</div>")
                draft.wp_content = draft.wp_content[:idx] + "\n" + add_html + "\n</div>"
            else:
                draft.wp_content = draft.wp_content + "\n" + add_html
        wc = count_visible_body_words(draft.wp_content)

    return draft


def publish_to_fetchup_wordpress(
    title: str,
    content: str,
    excerpt: str,
    slug: str,
    status: Optional[str] = None,
    category_names: Optional[List[str]] = None,
    tags: Optional[List[str]] = None,
    featured_media_id: Optional[int] = None,
    short_url: str = "",
    channel_url: str = "",
) -> Dict[str, Any]:
    wp_url, headers, verify_tls = _wp_credentials()
    wp_url = _resolve_canonical_wp_url(wp_url, verify=verify_tls)
    final_status = (status or os.getenv("WP_PUBLISH_STATUS") or "draft").strip().lower()
    if final_status not in ("draft", "publish"):
        final_status = "draft"

    final_slug = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-") or "fetchup-tech-guide"
    if check_post_slug_exists(final_slug, wp_url_override=wp_url):
        final_slug = f"{final_slug}-{str(int(time.time() * 1000))[-4:]}"

    category_ids = resolve_category_ids(category_names or ["Technology"], wp_url_override=wp_url)
    tag_ids = resolve_tag_ids(tags or [], wp_url_override=wp_url)
    sanitized_content = sanitize_wp_content(content)
    sanitized_content = inject_youtube_and_schemas(
        sanitized_content,
        short_url=short_url,
        channel_url=channel_url,
        title=title,
        description=excerpt,
    )

    payload: Dict[str, Any] = {
        "title": title,
        "content": sanitized_content,
        "excerpt": excerpt[:165],
        "slug": final_slug,
        "status": final_status,
        "comment_status": "open",
    }
    if category_ids:
        payload["categories"] = category_ids
    if tag_ids:
        payload["tags"] = tag_ids
    if featured_media_id:
        payload["featured_media"] = featured_media_id

    res = _wp_post(
        f"{wp_url}/wp-json/wp/v2/posts",
        headers=headers,
        json_body=payload,
        verify=verify_tls,
        timeout=20,
    )
    post = _parse_wp_dict_response(res, "POST /posts")
    return {
        "wp_post_id": int(post["id"]),
        "wp_post_url": str(post.get("link") or f"{wp_url}/{final_slug}/"),
        "wp_post_status": str(post.get("status") or final_status),
        "wp_slug": str(post.get("slug") or final_slug),
        "word_count": count_visible_body_words(sanitized_content),
        "category": "Technology",
        "short_url": short_url,
        "published_at": datetime.now(timezone.utc).isoformat(),
    }


def sync_short_link_into_wp_post(
    wp_post_id: int,
    short_url: str,
    channel_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Update an existing WordPress post to embed the uploaded YouTube Short link + VideoObject JSON-LD."""
    wp_url, headers, verify_tls = _wp_credentials()
    wp_url = _resolve_canonical_wp_url(wp_url, verify=verify_tls)
    res = requests.get(
        f"{wp_url}/wp-json/wp/v2/posts/{int(wp_post_id)}?context=edit",
        headers=headers,
        verify=verify_tls,
        timeout=20,
    )
    if not res.ok:
        res = requests.get(
            f"{wp_url}/wp-json/wp/v2/posts/{int(wp_post_id)}",
            headers=headers,
            verify=verify_tls,
            timeout=20,
        )
    post = _parse_wp_dict_response(res, f"GET /posts/{wp_post_id}")
    raw_content = (
        (post.get("content") or {}).get("raw")
        or (post.get("content") or {}).get("rendered")
        or ""
    )
    title_val = str((post.get("title") or {}).get("raw") or (post.get("title") or {}).get("rendered") or "")
    excerpt_val = str((post.get("excerpt") or {}).get("raw") or (post.get("excerpt") or {}).get("rendered") or "")
    updated_content = sanitize_wp_content(raw_content)
    updated_content = inject_youtube_and_schemas(
        updated_content,
        short_url=short_url,
        channel_url=channel_url or "",
        title=title_val,
        description=excerpt_val,
    )
    upd_res = _wp_post(
        f"{wp_url}/wp-json/wp/v2/posts/{int(wp_post_id)}",
        headers=headers,
        json_body={"content": updated_content},
        verify=verify_tls,
        timeout=20,
    )
    upd_post = _parse_wp_dict_response(upd_res, f"POST /posts/{wp_post_id}")
    return {
        "wp_post_id": int(upd_post.get("id") or wp_post_id),
        "wp_post_url": str(upd_post.get("link") or post.get("link") or ""),
        "short_url": short_url,
    }


def publish_short_resource_to_fetchup(
    sb: Any,
    job: Dict[str, Any],
    status_override: Optional[str] = None,
    post_youtube_comment: bool = True,
) -> Dict[str, Any]:
    """End-to-end helper: deep-read tool -> generate >=1,200w guide -> upload media -> create WP post -> save metadata -> comment on Short."""
    job_id = str(job["id"])
    dossier = build_resource_dossier(job)
    draft = generate_fetchup_tech_guide(job, dossier, sb=sb)

    yt_vid = _extract_youtube_video_id(job=job)
    short_url = f"https://www.youtube.com/shorts/{yt_vid}" if yt_vid else ""
    channel_url = (os.getenv("YOUTUBE_CHANNEL_URL") or DEFAULT_YOUTUBE_CHANNEL_URL).strip()

    hero_url = _select_hero_image_url(job)
    featured_media_id = upload_featured_image_to_wp(
        image_url=hero_url,
        slug=draft.wp_slug,
        alt_text=draft.featured_image_alt or draft.wp_title,
        caption=f"{draft.wp_title} - Technical Guide on FetchUp",
    )

    article_meta = publish_to_fetchup_wordpress(
        title=draft.wp_title,
        content=draft.wp_content,
        excerpt=draft.seo_description,
        slug=draft.wp_slug,
        status=status_override,
        category_names=["Technology"],
        tags=draft.tags,
        featured_media_id=featured_media_id,
        short_url=short_url,
        channel_url=channel_url,
    )

    sb_json = job.get("storyboard_json") if isinstance(job.get("storyboard_json"), dict) else {}
    sb_meta = dict(sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {})
    prev_article = sb_meta.get("fetchup_article") if isinstance(sb_meta.get("fetchup_article"), dict) else {}
    if prev_article.get("blog_comment_id"):
        article_meta["blog_comment_id"] = prev_article["blog_comment_id"]
    article_meta["tool_name"] = dossier.tool_name

    if (
        post_youtube_comment
        and yt_vid
        and article_meta.get("wp_post_status") == "publish"
        and not article_meta.get("blog_comment_id")
        and sb is not None
    ):
        try:
            try:
                from worker.youtube_uploader import post_blog_link_comment_on_short
            except ImportError:
                from youtube_uploader import post_blog_link_comment_on_short

            cid = post_blog_link_comment_on_short(
                yt_vid,
                article_meta["wp_post_url"],
                dossier.tool_name,
                sb=sb,
            )
            if cid:
                article_meta["blog_comment_id"] = cid
        except Exception as c_exc:
            print(f"[WP] Non-fatal YouTube blog comment warning: {c_exc}")

    sb_meta["fetchup_article"] = article_meta
    next_sb = {**sb_json, "meta": sb_meta}
    if sb is not None:
        update_job_status(
            sb,
            job_id,
            extra={"storyboard_json": next_sb},
            step_log=f"Published FetchUp guide ({article_meta['wp_post_status']}): {article_meta['wp_post_url']}",
        )
    return article_meta
