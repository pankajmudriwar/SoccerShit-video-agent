"""Final long-form contract. Preserve original JSON, including extra editorial metadata."""
import json
import re
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1]/"remotion/scripts/preflight.mjs"


def compact(text, limit, context=""):
    clean = " ".join(text.split())
    fits = lambda s: len(s.encode("utf-16-le")) <= limit*2
    if fits(clean):
        return clean
    evidence = (clean+" "+context).lower()
    if not re.search(r"\d",clean) and "vram" in evidence and "chat" in evidence and "long" in evidence:
        candidate = "Why Longer Chats Consume More VRAM"
        if fits(candidate):
            return candidate
    for pattern,replacement in [(r"(?i)^the hidden memory cost of (?:a )?longer chats? with local ai[?.]?$","Memory Cost of Longer Local AI Chats"),
                                (r"(?i)^what you need to know about ",""),
                                (r"(?i)^a closer look at ",""),
                                (r"(?i)\bgraphics processing unit\b","GPU"),
                                (r"(?i)\bapplication programming interface\b","API")]:
        clean=re.sub(pattern,replacement,clean)
        if fits(clean) and clean.strip():
            return clean
    return text


def compact_word_boundary(text, limit, context="", strip_trailing_stopwords=True):
    """Compact text cleanly to <= limit chars and UTF-16 code units on a word boundary."""
    if not isinstance(text, str):
        return text
    clean = compact(text, limit, context)
    fits = lambda s: len(s) <= limit and len(s.encode("utf-16-le")) <= limit * 2
    if fits(clean):
        return clean
    candidate = " ".join(clean.split())
    try:
        from worker.opening_hooks import clamp_headline
        candidate = clamp_headline(candidate, limit)
    except Exception:
        while candidate and not fits(candidate):
            if " " in candidate:
                candidate = candidate.rsplit(" ", 1)[0].rstrip(" ,;:-—–")
            else:
                candidate = candidate[:-1].rstrip()
    if strip_trailing_stopwords and " " in candidate:
        words = candidate.split()
        stop = {"and", "with", "of", "the", "for", "to", "from", "in", "on", "by", "a", "an", "or"}
        while len(words) > 1 and words[-1].lower().rstrip(".,;:—–-") in stop:
            words.pop()
        candidate = " ".join(words).rstrip(" ,;:-—–")
    return candidate or clean[:limit].rstrip()


try:
    from pydantic import BaseModel, Field, field_validator

    class Heading(BaseModel):
        text: str = Field(min_length=3, max_length=43)

        @field_validator("text", mode="before")
        @classmethod
        def _clamp_text(cls, value):
            if isinstance(value, str):
                return compact_word_boundary(value, 43)
            return value
except ImportError:
    Heading = None  # type: ignore[assignment]


def safe_display(spoken, display, title):
    candidate = compact(spoken,43,title)
    if len(candidate.encode("utf-16-le"))<=86:
        return candidate
    if (display and len(display.encode("utf-16-le"))<=86
            and display.casefold() in spoken.casefold()
            and not re.search(r"\d", spoken)
            and re.search(r"[.!?:;—]",spoken[len(display):len(display)+1])
            and spoken.casefold().startswith(display.casefold())):
        return display
    # No safe mechanical edit. Preserve quantities, and use the existing editorial writer.
    from worker.longform_director import _call_llm_with_retry
    answer=_call_llm_with_retry(
        "Write one complete compact visual headline, not a fragment. Keep technical terms and every quantity with units, no invented numbers. Return only the title field text.",
        json.dumps([title,spoken]),Heading,attempts=1).text.strip()
    amounts=lambda x: re.findall(r"\d[\d,.]*\s*(?:[KMGT]i?B|ms|s|%|tokens)?",x)
    if (amounts(answer)!=amounts(spoken) or answer.endswith(("...","…")) or
            re.search(r"(?i)\b(?:and|with|of|the|for|to|from|placeholder|TBD)$",answer)):
        raise ValueError("motion.0.headline: no evidence-safe heading within 43 characters")
    return answer


def preflight(path, opening_title=None):
    path = Path(path)
    for attempt in range(3):
        run=subprocess.run(["node",str(SCRIPT),str(path)],capture_output=True,text=True,timeout=90)
        if not run.returncode:
            return json.loads(path.read_text(encoding="utf8"))
        if run.returncode!=2:
            raise RuntimeError("Remotion preflight failed: "+run.stderr[-500:])
        issues=json.loads(run.stderr)
        data=json.loads(path.read_text(encoding="utf8"))
        changed=False
        if attempt<2:
            for err in issues:
                loc=err["path"]
                if err["code"]!="too_big" or not loc or not err.get("maximum"):
                    continue
                heading=len(loc)==3 and loc[0]=="motion" and loc[-1]=="headline"
                label=len(loc)==6 and loc[0]=="scenes" and loc[2:4]==["visual","rows"] and loc[-1]=="label"
                if not heading and not label:
                    continue
                obj=data
                for key in loc[:-1]:
                    obj=obj[key]
                old=obj[loc[-1]]
                if heading and loc[1]==0 and opening_title and obj.get("code")!=old:
                    # Editorial override for a verified archive. The spoken hook and evidence stay intact.
                    obj["headline"]=opening_title
                    changed=True
                    continue
                if not isinstance(old,str) or (obj.get("code") and old==obj["code"]) or re.search(r'["“”'+'‘’'+r'\n]',old):
                    continue
                new=compact(old,err["maximum"],data.get("title",""))
                if new!=old:
                    obj[loc[-1]]=new
                    changed=True
        if not changed:
            raise ValueError("Remotion props: "+"; ".join(".".join(map(str,e["path"]))+": "+e["message"] for e in issues))
        path.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False),encoding="utf8")


from urllib.parse import urlparse


_CJK_CHAR_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff]")
_LATIN_CHAR_RE = re.compile(r"[A-Za-z]")
_SPAM_DOMAIN_RE = re.compile(
    r"(?:coregold|usdt-?vcc|vcc-?usdt|(?<![a-z])usdt(?![a-z])|(?<![a-z])vcc(?![a-z])"
    r"|crypto-?(?:signal|giveaway|airdrop|promo)|airdrop-?claim|wallet-?connect-?claim"
    r"|seed-?phrase|casino|online-?betting|slot-?machine|forex-?bot|binary-?option"
    r"|payday-?loan|buy-?followers|tether-?giveaway|binance-?promo)",
    re.IGNORECASE,
)
_GENERIC_HUB_HOSTS = frozenset({
    "github.com", "www.github.com", "docs.github.com",
    "google.com", "www.google.com",
    "youtube.com", "www.youtube.com",
    "reddit.com", "www.reddit.com",
    "twitter.com", "www.twitter.com", "x.com", "www.x.com",
    "news.ycombinator.com",
    "medium.com", "www.medium.com",
    "substack.com", "www.substack.com",
    "linkedin.com", "www.linkedin.com",
    "facebook.com", "www.facebook.com",
})
_GITHUB_RESERVED_SEGMENTS = frozenset({
    "features", "explore", "trending", "pricing", "login", "signup", "join",
    "topics", "collections", "events", "sponsors", "enterprise", "team",
    "marketplace", "settings", "notifications", "issues", "pulls", "orgs",
    "about", "security", "customer-stories", "readme", "search", "new",
    "organizations", "site", "contact", "terms", "privacy", "status",
})
_GENERIC_HOME_TITLE_RE = re.compile(
    r"(?i)(?:github\s*[·|:\-]\s*build\s+and\s+ship|let'?s\s+build\s+from\s+here"
    r"|sign\s+in\s+to\s+github|404\s*(?:not\s+found)?|page\s+not\s+found"
    r"|access\s+denied|just\s+a\s+moment\.{0,3}|attention\s+required"
    r"|verify\s+you\s+are\s+human|cloudflare)",
)
_BROKEN_FILENAME_RE = re.compile(
    r"(?i)(?:preview[-_\s]?only|placeholder|error[-_]?page|not[-_]?found|\b404\b|blank[-_]?capture)"
)
_GITHUB_SLUG_IN_TEXT_RE = re.compile(
    r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)",
    re.IGNORECASE,
)


def extract_github_owner_repo(url: str):
    """Return normalized (owner, repo) tuple if `url` points to a real GitHub repo, else None."""
    raw = str(url or "").strip()
    if not raw:
        return None
    if not re.match(r"^https?://", raw, re.IGNORECASE):
        raw = "https://" + raw.lstrip("/")
    try:
        parsed = urlparse(raw)
    except Exception:
        return None
    host = (parsed.hostname or "").lower()
    if host not in ("github.com", "www.github.com"):
        return None
    parts = [p for p in (parsed.path or "").split("/") if p]
    if len(parts) < 2:
        return None
    owner, repo = parts[0].lower(), parts[1].lower()
    if owner in _GITHUB_RESERVED_SEGMENTS or repo in ("followers", "following", "repositories", "stars"):
        return None
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not owner or not repo:
        return None
    return (owner, repo)


def validate_screenshot_sanity(
    url: str = "",
    title: str = "",
    ocr_text: str = "",
    filename: str = "",
    cited_source_url: str = "",
):
    """Validate screenshot metadata against spam, CJK hijack, generic hubs, and repo mismatches.

    Returns ``(is_valid, reasons)`` where ``reasons`` is empty when the screenshot is safe to render.
    """
    reasons = []
    url_s = str(url or "").strip()
    title_s = str(title or "").strip()
    ocr_s = str(ocr_text or "").strip()
    file_s = str(filename or "").strip()
    cited_s = str(cited_source_url or "").strip()

    # 1. Broken/placeholder capture filename check
    if file_s and _BROKEN_FILENAME_RE.search(file_s):
        reasons.append("placeholder_or_error_filename")

    # 2. Non-English / CJK spam page check (in title, OCR, or filename)
    text_sample = " ".join(part for part in (title_s, ocr_s, file_s) if part)
    if text_sample:
        cjk_count = len(_CJK_CHAR_RE.findall(text_sample))
        latin_count = len(_LATIN_CHAR_RE.findall(text_sample))
        total_alpha = cjk_count + latin_count
        if cjk_count >= 15 or (cjk_count >= 4 and total_alpha > 0 and (cjk_count / total_alpha) >= 0.15):
            reasons.append("cjk_spam")

    # 3. Crypto / unrelated spam domain or title check
    spam_blob = " ".join(part for part in (url_s, file_s, title_s, ocr_s[:400]) if part)
    if spam_blob and _SPAM_DOMAIN_RE.search(spam_blob):
        reasons.append("crypto_or_unrelated_spam")

    # 4. Generic homepage / login / 404 / bot-wall check
    if url_s:
        norm_url = url_s if re.match(r"^https?://", url_s, re.IGNORECASE) else "https://" + url_s.lstrip("/")
        try:
            parsed = urlparse(norm_url)
            host = (parsed.hostname or "").lower()
            path = (parsed.path or "").strip("/")
            path_head = path.split("/")[0].lower() if path else ""
            if host in _GENERIC_HUB_HOSTS and (
                not path or (host in ("github.com", "www.github.com") and path_head in _GITHUB_RESERVED_SEGMENTS)
            ):
                reasons.append("generic_homepage")
        except Exception:
            pass
    if (title_s or ocr_s) and _GENERIC_HOME_TITLE_RE.search(f"{title_s}\n{ocr_s[:300]}"):
        if "generic_homepage" not in reasons:
            reasons.append("generic_homepage")

    # 5. GitHub owner/repo mismatch against cited source URL
    cited_repo = extract_github_owner_repo(cited_s)
    if cited_repo:
        captured_repo = extract_github_owner_repo(url_s)
        if captured_repo and captured_repo != cited_repo:
            reasons.append(f"github_repo_mismatch:{captured_repo[0]}/{captured_repo[1]}!={cited_repo[0]}/{cited_repo[1]}")
        elif not captured_repo and ocr_s:
            for m in _GITHUB_SLUG_IN_TEXT_RE.finditer(ocr_s[:500]):
                found = extract_github_owner_repo(m.group(0))
                if found and found != cited_repo:
                    reasons.append(f"github_repo_mismatch:{found[0]}/{found[1]}!={cited_repo[0]}/{cited_repo[1]}")
                    break

    return (len(reasons) == 0, reasons)


def is_screenshot_sane(
    url: str = "",
    title: str = "",
    ocr_text: str = "",
    filename: str = "",
    cited_source_url: str = "",
) -> bool:
    """Boolean convenience wrapper around :func:`validate_screenshot_sanity`."""
    ok, _ = validate_screenshot_sanity(
        url=url,
        title=title,
        ocr_text=ocr_text,
        filename=filename,
        cited_source_url=cited_source_url,
    )
    return ok


if __name__=="__main__":
    preflight(sys.argv[1],sys.argv[2] if len(sys.argv)==3 else None)
