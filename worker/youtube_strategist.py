"""
YouTube Shorts Growth Strategist (`worker/youtube_strategist.py`):
Generates SEO-validated title, description, tags (<480 total chars), pinned engagement
question, and optimal category ID using Gemini structured output.
"""

from __future__ import annotations

from typing import Any, List
from pydantic import BaseModel, Field, field_validator

from config import get_primary_model
from director_agent import call_gemini_structured


class YouTubeMetadata(BaseModel):
    title: str = Field(..., max_length=65, description="High-CTR title <= 65 chars, front-loaded hook, no spam caps.")
    description: str = Field(..., max_length=1200, description="2-line punchy hook + 3 bullets + #Shorts + 3-5 niche hashtags.")
    tags: List[str] = Field(..., min_length=8, max_length=18)
    pinned_comment: str = Field(..., max_length=300, description="High-engagement debate question for comment loops.")
    category_id: str = Field(default="28", description="YouTube Data API numeric category ID (e.g. '28' Sci & Tech, '27' Education).")

    @field_validator("title", mode="before")
    @classmethod
    def cap_title_len(cls, v: str) -> str:
        t = str(v).strip()
        return t[:62].rstrip() + "..." if len(t) > 65 else t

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
        return cleaned or ["Shorts", "Tech", "AI"]


def generate_youtube_strategy(
    client: Any,
    script_text: str,
    instructions: str = "",
) -> YouTubeMetadata:
    model = get_primary_model()
    system_prompt = (
        "You are an elite YouTube Shorts Growth Strategist optimizing CTR, watch time, and comment velocity. "
        "Craft sharp, curiosity-driven metadata strictly within YouTube character and SEO tag limits."
    )
    user_prompt = (
        f"FINAL VIDEO NARRATION:\n{script_text}\n\n"
        f"CREATOR NOTES:\n{instructions or 'Maximize Shorts discovery and thoughtful comments.'}\n\n"
        "Requirements:\n"
        "- `title`: Compare a search query, a visible failure and a practical payoff internally. Choose one <= 65 characters. Front-load the specific technology or user problem and match the first spoken promise. Only use claims demonstrated in the narration. Never use all-caps clickbait.\n"
        "- `description`: 2-line punchy hook, 3 short bullet takeaways, then `#Shorts` and 3-5 focused hashtags.\n"
        "- `tags`: Use only directly relevant entity, problem and solution search tags, combined character length under 480 characters.\n"
        "- `pinned_comment`: If the narration ends with a keyword CTA (e.g., 'Comment STACK'), deliver the promised resource list/links or setup summary matching that exact keyword; otherwise write one specific question about the viewer’s actual setup or tradeoff.\n"
        "- `category_id`: Numeric YouTube category ID string (e.g., '28' for Science & Technology, '27' for Education)."
    )
    return call_gemini_structured(client, model, system_prompt, user_prompt, YouTubeMetadata, role="story_writer")
