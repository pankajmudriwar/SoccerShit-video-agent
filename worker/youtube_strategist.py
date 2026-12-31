"""
YouTube Shorts Growth Strategist (`worker/youtube_strategist.py`):
Generates SEO-validated title, description, tags (<480 total chars), pinned engagement
question, and optimal category ID using Gemini structured output.
"""

from __future__ import annotations

import re
from typing import Any, List
from pydantic import BaseModel, Field, field_validator

from config import get_primary_model
from director_agent import call_gemini_structured

_HASHTAG_RE = re.compile(r"(?<!\w)#([A-Za-z0-9_]+)")


def _compact_word_boundary(text: str, max_len: int) -> str:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(clean) <= max_len:
        return clean
    words = clean.split()
    out: List[str] = []
    cur_len = 0
    for w in words:
        proj = cur_len + len(w) + (1 if out else 0)
        if proj > max_len:
            break
        out.append(w)
        cur_len = proj
    result = " ".join(out).rstrip(" ,:;|—-")
    if not result:
        return clean[:max_len].rstrip(" ,:;|—-")
    return result


def strip_hashtags_from_title(raw_title: str, max_len: int = 65) -> str:
    """Remove all hashtag tokens from Shorts YouTube titles and clamp on word boundaries."""
    t = str(raw_title or "").strip()
    # Drop trailing hashtag clusters entirely (e.g. "Why Docker Crashes #Shorts #Tech")
    t = re.sub(r"(?:\s+#[A-Za-z0-9_-]+)+\s*$", "", t)
    # Drop standalone common platform tags anywhere in the title
    t = re.sub(
        r"(?<!\w)#(?:shorts?|reels?|tiktok|viral|fyp|trending|techshorts?|aishorts?)\b",
        "",
        t,
        flags=re.IGNORECASE,
    )
    # Strip leading '#' from any remaining inline hashtag word so zero '#' remain
    t = re.sub(r"(?<!\w)#([A-Za-z0-9_-]+)", r"\1", t)
    t = re.sub(r"\s*[|•]\s*$", "", t)
    t = re.sub(r"\s+", " ", t).strip(" ,:;|—-")
    return _compact_word_boundary(t, max_len)


def limit_description_hashtags(desc: str, max_hashtags: int = 5) -> str:
    """Keep at most `max_hashtags` unique relevant hashtags in the Shorts description."""
    text = str(desc or "").strip()
    if not text:
        return text
    found = list(_HASHTAG_RE.finditer(text))
    if len(found) <= max_hashtags:
        return text
    keep_tags: List[str] = []
    keep_low: set[str] = set()
    for m in found:
        tag = m.group(1)
        if tag.lower() == "shorts" and "shorts" not in keep_low:
            keep_tags.append(tag.lower())
            keep_low.add("shorts")
            break
    for m in found:
        tag_low = m.group(1).lower()
        if tag_low in keep_low:
            continue
        if len(keep_tags) >= max_hashtags:
            break
        keep_tags.append(tag_low)
        keep_low.add(tag_low)
    seen_kept: set[str] = set()

    def _repl(match: re.Match[str]) -> str:
        low = match.group(1).lower()
        if low in keep_low and low not in seen_kept:
            seen_kept.add(low)
            return match.group(0)
        return ""

    cleaned = _HASHTAG_RE.sub(_repl, text)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return "\n".join(line.rstrip() for line in cleaned.splitlines()).strip()


class YouTubeMetadata(BaseModel):
    title: str = Field(..., max_length=65, description="High-CTR title <= 65 chars, 0 hashtags, front-loaded hook, no spam caps.")
    description: str = Field(..., max_length=1200, description="2-line punchy hook + 3 bullets + max 3-5 relevant hashtags incl. #Shorts.")
    tags: List[str] = Field(..., min_length=5, max_length=18)
    pinned_comment: str = Field(..., max_length=300, description="Concise grounded resource note or specific technical tradeoff question.")
    category_id: str = Field(default="28", description="YouTube Data API numeric category ID (e.g. '28' Sci & Tech, '27' Education).")

    @field_validator("title", mode="before")
    @classmethod
    def cap_title_len(cls, v: str) -> str:
        return strip_hashtags_from_title(v, max_len=65)

    @field_validator("description", mode="after")
    @classmethod
    def enforce_description_hashtags(cls, v: str) -> str:
        return limit_description_hashtags(v, max_hashtags=5)

    @field_validator("tags", mode="after")
    @classmethod
    def enforce_youtube_tags_limit(cls, tags: List[str]) -> List[str]:
        cleaned: List[str] = []
        total_chars = 0
        for raw in tags:
            tag = raw.strip().lstrip("#")
            if not tag or tag.lower() in {t.lower() for t in cleaned}:
                continue
            projected = total_chars + len(tag) + (1 if cleaned else 0)
            if projected > 475:
                break
            cleaned.append(tag)
            total_chars = projected
        return cleaned or ["Shorts", "Tech", "AI", "DeveloperTools", "OpenSource"]


def generate_youtube_strategy(
    client: Any,
    script_text: str,
    instructions: str = "",
) -> YouTubeMetadata:
    model = get_primary_model()
    system_prompt = (
        "You are an elite YouTube Shorts Growth Strategist optimizing CTR and watch time. "
        "Craft sharp, accurate metadata strictly within YouTube character and SEO tag limits. "
        "Never stuff hashtags into titles and never write comment-bait fluff."
    )
    user_prompt = (
        f"FINAL VIDEO NARRATION:\n{script_text}\n\n"
        f"CREATOR NOTES:\n{instructions or 'Maximize Shorts discovery with clear, accurate developer metadata.'}\n\n"
        "Requirements:\n"
        "- `title`: Compare a search query, a visible failure, and a practical payoff internally. Choose one <= 65 characters with ZERO hashtags (#). Front-load the specific technology or user problem and match the first spoken promise. Only use claims demonstrated in the narration. Never use all-caps clickbait.\n"
        "- `description`: 2-line punchy hook, 3 short bullet takeaways, then 3-5 focused hashtags total (including `#Shorts`, never more than 5 hashtags).\n"
        "- `tags`: 5-12 directly relevant entity, problem, and solution search tags, combined character length under 480 characters.\n"
        "- `pinned_comment`: Give the exact repo/command/resource summary matching what was shown in the video, or one specific technical tradeoff note. Zero comment-bait fluff ('like & subscribe', 'comment below for link', 'drop a 🔥').\n"
        "- `category_id`: Numeric YouTube category ID string (e.g., '28' for Science & Technology, '27' for Education)."
    )
    return call_gemini_structured(client, model, system_prompt, user_prompt, YouTubeMetadata, role="story_writer")
