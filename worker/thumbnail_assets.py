"""
Shared Human-Subject Asset Sourcing & Rights Gate (`worker/thumbnail_assets.py`).

Strict sourcing priority (commercial-safe, zero fake celebrity endorsements):
  1. Approved local / owner-curated press or portrait asset (`approved-assets.json`
     requiring approved=True, rights, sha256, credit, subject, relevance_keywords)
  2. Wikimedia Commons search ONLY when the person (CEO/founder/creator/researcher/
     maintainer) is directly named in source_text and connected to title, with
     verified commercial-allowed license (CC0, Public domain, CC-BY, CC-BY-SA;
     rejects NC, ND, fair-use, and missing/unknown licenses)
  3. Pexels API search (only when PEXELS_API_KEY is configured), filtering
     orientation/dimensions and recording photographer + Pexels License credit
  4. Optional synthetic original editorial illustration via generate_image_with_fallback
     (no real celebrity likeness, no text/letters/watermarks)
"""

from __future__ import annotations

import base64
import hashlib
import html as _html
import io
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from PIL import Image

USER_AGENT = "FetchUpVideoAgent/1.0 (+https://fetchup.xyz; editorial-thumbnail-rights-gate)"
MAX_ASSET_BYTES = 12_000_000
MIN_IMAGE_DIM = 400

_ROLE_WORDS = (
    r"co[\s-]?founder|founder|ceo|cto|coo|cfo|chief\s+executive|president|chairman|"
    r"creator|author|maintainer|architect|lead\s+developer|principal\s+engineer|"
    r"researcher|scientist|inventor|director"
)
_NAME_BEFORE_ROLE_RE = re.compile(
    rf"\b([A-Z][a-z]{{1,20}}(?:\s+[A-Z][a-z]{{1,20}}){{1,2}})\s*,\s*(?:(?i:the)\s+)?(?:[A-Za-z0-9&.-]+\s+){{0,3}}(?i:({_ROLE_WORDS}))\b"
)
_ROLE_BEFORE_NAME_RE = re.compile(
    rf"\b(?i:({_ROLE_WORDS}))\s+(?:(?i:of)\s+[A-Z][A-Za-z0-9&.-]+\s+)?([A-Z][a-z]{{1,20}}(?:\s+[A-Z][a-z]{{1,20}}){{1,2}})\b"
)
_NON_PERSON_TOKENS = frozenset({
    "open", "source", "machine", "learning", "deep", "dive", "new", "york", "san", "francisco",
    "google", "cloud", "amazon", "web", "services", "microsoft", "azure", "apple", "silicon",
    "local", "stack", "pull", "request", "github", "repo", "visual", "studio", "command", "line",
    "artificial", "intelligence", "neural", "network", "data", "science", "software", "engineering",
    "chief", "executive", "vice", "president", "next", "version", "major", "release", "tech", "news",
    "blackwell", "gpu", "gpus", "nvidia", "intel", "amd", "linux", "docker", "kubernetes", "postgres",
    "python", "react", "vite", "node", "zero", "cost", "fast", "free", "paid", "system", "design",
    "united", "states", "european", "union", "silicon", "valley", "wall", "street", "big", "tech",
})
_TITLE_STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "that", "this", "your", "how", "why", "what", "when",
    "into", "over", "under", "about", "after", "before", "new", "now", "just", "all", "are", "was",
    "not", "but", "can", "will", "its", "out", "use", "using", "deep", "dive", "guide", "video",
    "breakdown", "explained", "review", "launch", "update", "news", "story", "truth", "actually",
})
_HUMAN_TOPIC_RE = re.compile(
    r"\b(?:developer\w*|engineer\w*|founder\w*|programmer\w*|coder\w*|team\w*|on[\s-]call|"
    r"outage|debug\w*|burnout|startup\w*|interview\w*|hiring|reaction\w*|frustrat\w*|maintainer\w*)\b",
    re.I,
)
_BAD_COMMONS_TITLE_RE = re.compile(
    r"\b(?:logo|icon|wordmark|signature|autograph|flag|coat\s+of\s+arms|diagram|chart|graph|"
    r"map|grave|tomb|building|headquarters|campus|hq|office|store|screenshot|book\s+cover|poster)\b",
    re.I,
)


def empty_asset_result() -> Dict[str, Any]:
    return {
        "path": "",
        "data_uri": "",
        "source": "none",
        "license": "",
        "license_url": "",
        "credit": "",
        "subject_name": "",
        "subject_role": "",
        "is_human": False,
        "verified_rights": False,
        "illustration": False,
    }


def _strip_html(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", str(raw or ""))
    return re.sub(r"\s+", " ", _html.unescape(txt)).strip()


def _file_to_data_uri(path: Path) -> str:
    raw = path.read_bytes()
    ext = path.suffix.lower()
    mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _save_normalized_image(raw_bytes: bytes, dest: Path, max_dim: int = 1280) -> Tuple[int, int, str]:
    """Validate image bytes with Pillow, normalize to RGB JPEG, and return (w, h, data_uri)."""
    with Image.open(io.BytesIO(raw_bytes)) as im:
        im = im.convert("RGB")
        w, h = im.size
        if w < MIN_IMAGE_DIM or h < MIN_IMAGE_DIM:
            raise ValueError(f"Image too small: {w}x{h}")
        if max(w, h) > max_dim:
            im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        w, h = im.size
        dest.parent.mkdir(parents=True, exist_ok=True)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=88, optimize=True)
        out_bytes = buf.getvalue()
    dest.write_bytes(out_bytes)
    uri = f"data:image/jpeg;base64,{base64.b64encode(out_bytes).decode('ascii')}"
    return w, h, uri


def _default_http_get_json(url: str, headers: Optional[Dict[str, str]] = None, timeout: float = 12.0) -> Dict[str, Any]:
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _default_http_get_bytes(url: str, headers: Optional[Dict[str, str]] = None, timeout: float = 15.0) -> bytes:
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(MAX_ASSET_BYTES + 1)
    if len(data) > MAX_ASSET_BYTES:
        raise ValueError("Remote image exceeded maximum allowed size")
    return data


def is_commercial_allowed_license(license_short: str, license_url: str = "") -> bool:
    """Allow only CC0, Public domain, CC-BY, and CC-BY-SA. Reject NC, ND, fair-use, and unknown/missing."""
    short = re.sub(r"\s+", " ", str(license_short or "")).strip()
    url = str(license_url or "").strip().lower()
    if not short and not url:
        return False
    combined = f"{short} {url}".lower()
    # Hard reject restrictive or ambiguous clauses first.
    if re.search(r"\b(?:nc|non[\s-]?commercial|nd|no[\s-]?deriv\w*|fair\s+use|all\s+rights\s+reserved|copyrighted|editorial\s+only|gpl|lgpl|agpl|gfdl)\b", combined):
        return False
    if re.search(r"/by-(?:nc|nd)(?:-|/|$)", url):
        return False
    # Explicit commercial-friendly allowlist.
    if re.search(r"\b(?:cc0|cc[\s-]0|public\s+domain|pd(?:[\s-]|$)|zero/1\.0)\b", combined):
        return True
    if re.search(r"\bcc[\s-]+by(?:[\s-]+sa)?(?:\s+\d(?:\.\d)?)?(?:\s+(?:international|unported|deed|en|us|de|fr|gb|nl|at|ch|jp|ca|au))?\b", short.lower()):
        return True
    if re.search(r"creativecommons\.org/licenses/by(?:-sa)?/\d", url):
        return True
    if re.search(r"creativecommons\.org/publicdomain/(?:zero|mark)", url):
        return True
    return False


def _is_plausible_person_name(candidate: str) -> bool:
    parts = [p.strip(".,;:") for p in candidate.split() if p.strip(".,;:")]
    if not (2 <= len(parts) <= 3):
        return False
    for p in parts:
        if not p[:1].isupper() or len(p) < 2:
            return False
        if p.lower() in _NON_PERSON_TOKENS:
            return False
    return True


def _entity_tokens(text: str) -> List[str]:
    tokens: List[str] = []
    for raw in re.findall(r"[A-Za-z0-9][A-Za-z0-9+.-]*", str(text or "")):
        low = raw.lower().strip(".,;:")
        if len(low) >= 3 and low not in _TITLE_STOPWORDS:
            tokens.append(low)
    return tokens


def is_person_relevant_to_story(person_name: str, source_text: str, title: str = "") -> bool:
    """Verify person is directly named in source_text AND connected to title (never pull unrelated celebrities)."""
    name = re.sub(r"\s+", " ", str(person_name or "")).strip()
    if not name or len(name.split()) < 2:
        return False
    src = str(source_text or "")
    ttl = str(title or "")
    if not src.strip():
        return False
    name_pat = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.I)
    match = name_pat.search(src)
    if not match:
        return False
    if not ttl.strip():
        return True
    # Direct name or surname match in title.
    if name_pat.search(ttl):
        return True
    surname = name.split()[-1]
    if len(surname) >= 4 and re.search(rf"(?<!\w){re.escape(surname)}(?!\w)", ttl, re.I):
        return True
    # Entity link: a title topic/company token appears right next to the person mention in source_text.
    ttl_ents = set(_entity_tokens(ttl))
    if not ttl_ents:
        return False
    lo = max(0, match.start() - 140)
    hi = min(len(src), match.end() + 140)
    window_ents = set(_entity_tokens(src[lo:hi]))
    return bool(ttl_ents & window_ents)


def _extract_named_subjects(text: str, title: str = "") -> List[Tuple[str, str]]:
    blob = f"{title}. {text}" if title else str(text or "")
    found: List[Tuple[str, str]] = []
    seen: set[str] = set()
    for m in _NAME_BEFORE_ROLE_RE.finditer(blob):
        name = re.sub(r"\s+", " ", m.group(1)).strip()
        role = re.sub(r"\s+", " ", m.group(2)).strip()
        key = name.lower()
        if key not in seen and _is_plausible_person_name(name):
            seen.add(key)
            found.append((name, role.upper() if len(role) <= 3 else role.title()))
    for m in _ROLE_BEFORE_NAME_RE.finditer(blob):
        role = re.sub(r"\s+", " ", m.group(1)).strip()
        name = re.sub(r"\s+", " ", m.group(2)).strip()
        key = name.lower()
        if key not in seen and _is_plausible_person_name(name):
            seen.add(key)
            found.append((name, role.upper() if len(role) <= 3 else role.title()))
    return found


def should_feature_human(text: str, title: str = "") -> Dict[str, Any]:
    """Detect whether a thumbnail should feature a verified named person or a developer/human subject."""
    source_txt = str(text or "")
    title_txt = str(title or "")
    for name, role in _extract_named_subjects(source_txt, title_txt):
        if is_person_relevant_to_story(name, source_txt or title_txt, title_txt):
            return {
                "should_feature": True,
                "subject_name": name,
                "subject_role": role,
                "is_named_person": True,
                "reason": f"Directly named {role} ({name}) connected to story topic",
            }
    blob = f"{title_txt} {source_txt}"
    m = _HUMAN_TOPIC_RE.search(blob)
    if m:
        return {
            "should_feature": True,
            "subject_name": "",
            "subject_role": "Developer",
            "is_named_person": False,
            "reason": f"Human/developer topic keyword matched ({m.group(0)})",
        }
    return {
        "should_feature": False,
        "subject_name": "",
        "subject_role": "",
        "is_named_person": False,
        "reason": "No named person or human-reaction angle detected",
    }


def load_approved_local_asset(
    approved_assets_dir: Optional[Path],
    source_text: str = "",
    title: str = "",
    out_dir: Optional[Path] = None,
    manifest_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Load an owner-curated asset matching fetchup_motion.py approved-assets.json rights & sha256 contract."""
    base_dir: Optional[Path] = None
    m_path: Optional[Path] = None
    if manifest_path and Path(manifest_path).exists():
        m_path = Path(manifest_path)
        base_dir = m_path.parent
    elif approved_assets_dir and Path(approved_assets_dir).exists():
        base_dir = Path(approved_assets_dir)
        cand = base_dir / "approved-assets.json"
        if cand.exists():
            m_path = cand
    if not m_path or not base_dir:
        return None

    try:
        manifest = json.loads(m_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(manifest, dict):
        return None

    blob_low = f"{title} {source_text}".lower()
    entries = manifest.get("assets") if isinstance(manifest.get("assets"), list) else list(manifest.values())
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if entry.get("approved") is not True:
            continue
        rights = str(entry.get("rights") or "").strip()
        expected_sha = str(entry.get("sha256") or "").strip().lower()
        credit = str(entry.get("credit") or "").strip()
        subject = str(entry.get("subject") or "").strip()
        keywords = entry.get("relevance_keywords")
        if not (rights and expected_sha and credit and subject and isinstance(keywords, list) and keywords):
            continue
        rel_hit = any(str(kw).strip().lower() in blob_low for kw in keywords if str(kw).strip())
        if not rel_hit and subject.lower() not in blob_low:
            continue
        rel_file = str(entry.get("file") or entry.get("path") or "").strip()
        if not rel_file:
            continue
        asset_path = Path(rel_file) if Path(rel_file).is_absolute() else (base_dir / rel_file)
        if not asset_path.exists():
            continue
        raw = asset_path.read_bytes()
        if hashlib.sha256(raw).hexdigest().lower() != expected_sha:
            continue
        try:
            dest = (Path(out_dir) / "subject_approved.jpg") if out_dir else asset_path
            if out_dir:
                _save_normalized_image(raw, dest)
                data_uri = _file_to_data_uri(dest)
            else:
                data_uri = _file_to_data_uri(asset_path)
            return {
                "path": str(dest),
                "data_uri": data_uri,
                "source": "approved_local",
                "license": rights,
                "license_url": str(entry.get("license_url") or ""),
                "credit": credit[:120],
                "subject_name": subject,
                "subject_role": str(entry.get("subject_role") or ""),
                "is_human": bool(entry.get("is_human", True)),
                "verified_rights": True,
                "illustration": False,
            }
        except Exception:
            continue
    return None


def search_wikimedia_person_portrait(
    person_name: str,
    source_text: str,
    title: str = "",
    out_dir: Optional[Path] = None,
    subject_role: str = "",
    http_get_json: Optional[Callable[..., Dict[str, Any]]] = None,
    http_get_bytes: Optional[Callable[..., bytes]] = None,
) -> Optional[Dict[str, Any]]:
    """Search Wikimedia Commons for a verified, commercial-safe portrait of a story-named public figure."""
    if not is_person_relevant_to_story(person_name, source_text, title):
        return None
    name_clean = re.sub(r"\s+", " ", person_name).strip()
    name_tokens = [t.lower() for t in name_clean.split() if len(t) >= 2]
    if len(name_tokens) < 2:
        return None

    get_json = http_get_json or _default_http_get_json
    get_bytes = http_get_bytes or _default_http_get_bytes

    params = urllib.parse.urlencode({
        "action": "query",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrlimit": "8",
        "gsrsearch": f"{name_clean} portrait",
        "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata",
        "format": "json",
    })
    api_url = f"https://commons.wikimedia.org/w/api.php?{params}"
    try:
        payload = get_json(api_url)
    except Exception:
        return None

    pages = ((payload or {}).get("query") or {}).get("pages") or {}
    if not isinstance(pages, dict):
        return None

    best_candidate: Optional[Dict[str, Any]] = None
    best_score = -1

    for page in pages.values():
        if not isinstance(page, dict):
            continue
        file_title = str(page.get("title") or "")
        if _BAD_COMMONS_TITLE_RE.search(file_title):
            continue
        infos = page.get("imageinfo") or []
        if not infos or not isinstance(infos[0], dict):
            continue
        info = infos[0]
        mime = str(info.get("mime") or "").lower()
        if mime not in {"image/jpeg", "image/png", "image/webp"}:
            continue
        width = int(info.get("width") or 0)
        height = int(info.get("height") or 0)
        if width < MIN_IMAGE_DIM or height < MIN_IMAGE_DIM:
            continue
        aspect = width / max(1, height)
        if aspect < 0.45 or aspect > 2.2:
            continue
        img_url = str(info.get("url") or "").strip()
        if not img_url.startswith("https://"):
            continue

        ext = info.get("extmetadata") or {}
        if not isinstance(ext, dict):
            continue
        lic_short = _strip_html((ext.get("LicenseShortName") or {}).get("value") or "")
        lic_url = _strip_html((ext.get("LicenseUrl") or {}).get("value") or "")
        if not is_commercial_allowed_license(lic_short, lic_url):
            continue

        desc = _strip_html((ext.get("ImageDescription") or {}).get("value") or "")
        artist = _strip_html((ext.get("Artist") or {}).get("value") or "")
        credit_raw = _strip_html((ext.get("Credit") or {}).get("value") or "")
        identity_blob = f"{file_title} {desc}".lower()
        if not all(re.search(rf"(?<!\w){re.escape(tok)}(?!\w)", identity_blob) for tok in name_tokens):
            continue

        score = 10
        if name_clean.lower() in file_title.lower():
            score += 6
        if "portrait" in identity_blob or "speaking" in identity_blob or "keynote" in identity_blob:
            score += 3
        if 0.65 <= aspect <= 1.55:
            score += 2
        if score > best_score:
            best_score = score
            best_candidate = {
                "url": img_url,
                "license": lic_short,
                "license_url": lic_url,
                "credit": (artist or credit_raw or "Wikimedia Commons contributor")[:120],
            }

    if not best_candidate:
        return None

    try:
        raw_bytes = get_bytes(best_candidate["url"])
        slug = re.sub(r"[^a-z0-9]+", "_", name_clean.lower()).strip("_")[:28] or "subject"
        target_dir = Path(out_dir) if out_dir else Path(".")
        dest = target_dir / f"subject_wm_{slug}.jpg"
        _, _, data_uri = _save_normalized_image(raw_bytes, dest)
        return {
            "path": str(dest),
            "data_uri": data_uri,
            "source": "wikimedia_commons",
            "license": best_candidate["license"],
            "license_url": best_candidate["license_url"],
            "credit": f"{best_candidate['credit']} ({best_candidate['license']})",
            "subject_name": name_clean,
            "subject_role": subject_role,
            "is_human": True,
            "verified_rights": True,
            "illustration": False,
        }
    except Exception:
        return None


def search_pexels_human_asset(
    query: str,
    out_dir: Optional[Path] = None,
    orientation: str = "portrait",
    http_get_json: Optional[Callable[..., Dict[str, Any]]] = None,
    http_get_bytes: Optional[Callable[..., bytes]] = None,
) -> Optional[Dict[str, Any]]:
    """Search Pexels API when PEXELS_API_KEY is configured; record photographer and Pexels License."""
    api_key = os.getenv("PEXELS_API_KEY", "").strip()
    if not api_key:
        return None
    ori = "landscape" if str(orientation or "portrait").lower() in {"landscape", "16:9", "wide"} else "portrait"
    clean_q = re.sub(r"\s+", " ", str(query or "software developer desk")).strip()[:80]
    params = urllib.parse.urlencode({"query": clean_q, "orientation": ori, "per_page": "8"})
    url = f"https://api.pexels.com/v1/search?{params}"
    get_json = http_get_json or _default_http_get_json
    get_bytes = http_get_bytes or _default_http_get_bytes
    try:
        payload = get_json(url, headers={"Authorization": api_key})
    except Exception:
        return None
    photos = (payload or {}).get("photos") or []
    if not isinstance(photos, list):
        return None
    for photo in photos:
        if not isinstance(photo, dict):
            continue
        w = int(photo.get("width") or 0)
        h = int(photo.get("height") or 0)
        if w < 600 or h < 600:
            continue
        if ori == "portrait" and w > h * 1.15:
            continue
        if ori == "landscape" and h > w * 1.15:
            continue
        srcs = photo.get("src") or {}
        img_url = str(srcs.get("large2x") or srcs.get("large") or srcs.get("original") or "").strip()
        if not img_url.startswith("https://"):
            continue
        photographer = str(photo.get("photographer") or "Pexels Contributor").strip()
        photo_url = str(photo.get("url") or "https://www.pexels.com/license/").strip()
        try:
            raw_bytes = get_bytes(img_url)
            target_dir = Path(out_dir) if out_dir else Path(".")
            dest = target_dir / f"subject_pexels_{photo.get('id', 'img')}.jpg"
            _, _, data_uri = _save_normalized_image(raw_bytes, dest)
            return {
                "path": str(dest),
                "data_uri": data_uri,
                "source": "pexels",
                "license": "Pexels License",
                "license_url": "https://www.pexels.com/license/",
                "credit": f"Photo by {photographer} on Pexels ({photo_url})"[:160],
                "subject_name": "",
                "subject_role": "Developer",
                "is_human": True,
                "verified_rights": True,
                "illustration": False,
            }
        except Exception:
            continue
    return None


def generate_editorial_illustration_asset(
    topic: str,
    out_dir: Path,
    aspect_ratio: str = "9:16",
    image_gen_fn: Optional[Callable[..., Optional[Dict[str, Any]]]] = None,
) -> Optional[Dict[str, Any]]:
    """Generate an original synthetic editorial illustration (zero celebrity likeness, zero text/watermarks)."""
    gen = image_gen_fn
    if gen is None:
        try:
            from worker.llm_router import generate_image_with_fallback
            gen = generate_image_with_fallback
        except Exception:
            return None
    clean_topic = re.sub(r"\s+", " ", str(topic or "modern software architecture")).strip()[:120]
    prompt = (
        f"Original stylized editorial vector-inspired illustration representing '{clean_topic}'. "
        "Clean studio lighting, rich tactile depth, modern magazine art direction. "
        "Strictly NO real celebrity or public figure likeness, NO photorealistic impersonation, "
        "NO text, NO letters, NO numbers, NO logos, NO watermarks."
    )
    dest = Path(out_dir) / "subject_editorial_illustration.jpg"
    try:
        res = gen(prompt, dest, aspect_ratio=aspect_ratio)
        if not res or not res.get("path"):
            return None
        p = Path(res["path"])
        if not p.exists():
            return None
        data_uri = _file_to_data_uri(p)
        return {
            "path": str(p),
            "data_uri": data_uri,
            "source": "editorial_illustration",
            "license": "Synthetic Original",
            "license_url": "",
            "credit": f"Original illustration ({res.get('model') or 'image_gen'})",
            "subject_name": "",
            "subject_role": "",
            "is_human": False,
            "verified_rights": True,
            "illustration": True,
        }
    except Exception:
        return None


def resolve_thumbnail_subject_asset(
    source_text: str = "",
    title: str = "",
    out_dir: Optional[Path] = None,
    orientation: str = "portrait",
    approved_assets_dir: Optional[Path] = None,
    manifest_path: Optional[Path] = None,
    allow_network: bool = True,
    allow_image_gen: bool = False,
    http_get_json: Optional[Callable[..., Dict[str, Any]]] = None,
    http_get_bytes: Optional[Callable[..., bytes]] = None,
    image_gen_fn: Optional[Callable[..., Optional[Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    """Resolve the best rights-verified thumbnail subject asset following the 4-tier priority chain."""
    # Tier 1: Approved local / owner-curated manifest.
    local = load_approved_local_asset(
        approved_assets_dir=approved_assets_dir,
        source_text=source_text,
        title=title,
        out_dir=out_dir,
        manifest_path=manifest_path,
    )
    if local:
        return local

    human_info = should_feature_human(source_text, title)

    # Tier 2: Wikimedia Commons ONLY for directly named, story-relevant people.
    if allow_network and human_info.get("is_named_person") and human_info.get("subject_name"):
        wm = search_wikimedia_person_portrait(
            person_name=human_info["subject_name"],
            source_text=source_text,
            title=title,
            out_dir=out_dir,
            subject_role=human_info.get("subject_role", ""),
            http_get_json=http_get_json,
            http_get_bytes=http_get_bytes,
        )
        if wm:
            return wm

    # Tier 3: Pexels (only when PEXELS_API_KEY is configured and human subject makes sense).
    if allow_network and human_info.get("should_feature"):
        q = "software engineer focused laptop desk" if "developer" in human_info.get("subject_role", "").lower() else "tech founder studio portrait"
        px = search_pexels_human_asset(
            query=q,
            out_dir=out_dir,
            orientation=orientation,
            http_get_json=http_get_json,
            http_get_bytes=http_get_bytes,
        )
        if px:
            return px

    # Tier 4: Optional synthetic original editorial illustration.
    if allow_image_gen and out_dir is not None:
        aspect = "16:9" if str(orientation).lower() in {"landscape", "16:9", "wide"} else "1:1"
        ill = generate_editorial_illustration_asset(
            topic=title or source_text[:120],
            out_dir=Path(out_dir),
            aspect_ratio=aspect,
            image_gen_fn=image_gen_fn,
        )
        if ill:
            return ill

    return empty_asset_result()
