"""
Centralized Zero-Repetition Topic Deduplication Engine (`worker/topic_dedup.py`).
Builds a full covered-topics ledger across:
  1. `yt_video_insights`
  2. Live YouTube channel uploads (8s timeout, non-fatal fallback)
  3. `video_jobs` (excluding 'cancelled')
  4. `yt_content_ideas` (queued/used/published/suggested)

Runs 4 deterministic duplicate checks:
  1. Exact / normalized title match
  2. Fuzzy title/topic similarity (SequenceMatcher >= 0.60 title, >= 0.68 title+hook)
  3. Meaningful token Jaccard overlap (>= 0.42 or >= 3 shared non-filler tokens)
  4. Primary hero entity & listicle tool overlap collision
"""

from __future__ import annotations

import difflib
import re
from typing import Any, Dict, List, Optional, Set, Tuple

FILLER_STOPWORDS: Set[str] = {
    "free", "ai", "tool", "tools", "github", "open", "source", "opensource",
    "paid", "replace", "replaces", "replacement", "stop", "paying", "best",
    "top", "new", "secret", "agent", "agents", "software", "app", "apps",
    "2025", "2026", "2027", "how", "why", "this", "that", "just", "your",
    "for", "with", "the", "and", "from", "into", "short", "shorts",
    "a", "an", "in", "on", "to", "of", "is", "are", "was", "it", "you",
    "what", "when", "will", "can", "all", "more", "than", "one", "using",
    "use", "used", "without", "alternatives", "alternative", "locally", "local",
    "google", "nightmare", "worst", "raised", "beats", "runs", "model",
}

# A shared verb or broad platform alone cannot establish a repeated story.
# These words still participate in full title similarity and token overlap.
GENERIC_ENTITIES = set((
    "find fix detect run build save check inspect avoid test compare use debug trace monitor deploy "
    "verify restore make install prevent reduce protect replace try watch meet learn get keep see "
    "does could should can here before after never only now still did show start instead "
    "linux docker kubernetes cloud aws git python server developers developer security database sql"
).split())

KNOWN_HERO_ENTITIES: Tuple[str, ...] = (
    "nano banana", "openai dot", "claude code", "google nano banana",
    "n8n", "exa", "openclaw", "hermes", "openhands", "nanobot",
    "coolify", "hoppscotch", "vaultwarden", "penpot", "libreoffice",
    "upscayl", "appflowy", "localsend", "recordly", "moneyprinter",
    "deepseek", "ollama", "supabase", "hyperframes", "playwright",
    "perplexity", "cursor", "windsurf", "notion", "zapier", "make",
    "warp", "raycast", "obsidian", "logseq", "affine", "plane",
    "dify", "langflow", "flowise", "crewai", "autogen", "pocketbase",
)


def normalize_title_text(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def extract_meaningful_tokens(text: str) -> Set[str]:
    norm = normalize_title_text(text)
    tokens: Set[str] = set()
    for tok in norm.split():
        if len(tok) <= 1 or tok in FILLER_STOPWORDS:
            continue
        if tok.isdigit() and len(tok) <= 2:
            continue
        tokens.add(tok)
    return tokens


def extract_hero_entities(text: str, extra_tools: Optional[List[str]] = None) -> List[str]:
    """Extract canonical hero entities (known tools/models, GitHub owner/repo, proper nouns)."""
    raw = text or ""
    low = normalize_title_text(raw)
    found: List[str] = []
    seen: Set[str] = set()

    def _add(ent: str) -> None:
        e = normalize_title_text(ent)
        if not e or e in FILLER_STOPWORDS or e in GENERIC_ENTITIES or len(e) <= 1:
            return
        if e not in seen:
            seen.add(e)
            found.append(e)

    # 1. Explicit tool names (e.g. from resource_bundle)
    for t in (extra_tools or []):
        _add(t)

    # 2. GitHub owner/repo slugs
    for m in re.finditer(r"\b([a-z0-9_.\-]+/[a-z0-9_.\-]+)\b", raw, flags=re.IGNORECASE):
        slug = m.group(1).lower()
        _add(slug)
        _add(slug.split("/")[-1])

    # 3. Known multi-word & single-word hero entities
    for ent in sorted(KNOWN_HERO_ENTITIES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(ent)}\b", low):
            _add(ent)

    # 4. Capitalized proper nouns / product names in original text (skipping sentence-start stopwords)
    for m in re.finditer(r"\b([A-Z][A-Za-z0-9.\-]{2,}(?:\s+[A-Z][A-Za-z0-9.\-]{2,})?)\b", raw):
        cand = m.group(1).strip()
        cand_low = normalize_title_text(cand)
        if cand_low and cand_low not in FILLER_STOPWORDS:
            # Avoid adding 2-word phrase if both words are stopwords
            words = [w for w in cand_low.split() if w not in FILLER_STOPWORDS and w not in GENERIC_ENTITIES]
            if words:
                _add(" ".join(words))

    return found


def _is_listicle_title(title: str) -> bool:
    low = (title or "").lower()
    return bool(re.search(r"\b([3-9]|1[0-5])\s+(free|open|best|top|ai|github|tools|apps|alternatives)", low))


def _fetch_live_youtube_titles(sb: Any, timeout_sec: int = 8) -> Tuple[List[Dict[str, Any]], bool]:
    """Fetch up to 50 latest uploaded video titles directly from YouTube Data API v3."""
    import socket
    from googleapiclient.discovery import build
    from worker.youtube_uploader import get_oauth_credentials

    old_to = socket.getdefaulttimeout()
    socket.setdefaulttimeout(timeout_sec)
    try:
        creds = get_oauth_credentials(sb, require_scopes=None)
        youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
        ch_res = youtube.channels().list(mine=True, part="contentDetails").execute()
        items = ch_res.get("items") or []
        if not items:
            return [], True
        uploads_pl = (items[0].get("contentDetails") or {}).get("relatedPlaylists", {}).get("uploads")
        if not uploads_pl:
            return [], True

        pl_res = youtube.playlistItems().list(
            playlistId=uploads_pl,
            part="snippet",
            maxResults=50,
        ).execute()
        out: List[Dict[str, Any]] = []
        for p in pl_res.get("items") or []:
            snip = p.get("snippet") or {}
            t = (snip.get("title") or "").strip()
            vid = (snip.get("resourceId") or {}).get("videoId") or ""
            if t:
                out.append({
                    "title": t,
                    "source": "youtube_live",
                    "video_id": vid,
                    "published_at": snip.get("publishedAt"),
                    "tools": [],
                })
        return out, True
    except Exception as exc:
        print(f"[TopicDedup] Live YouTube check skipped ({type(exc).__name__}: {str(exc)[:100]})")
        return [], False
    finally:
        socket.setdefaulttimeout(old_to)


def build_covered_ledger(sb: Any, include_live_youtube: bool = True) -> Dict[str, Any]:
    """
    Build the complete covered-topics ledger from:
      a) yt_video_insights
      b) Live YouTube uploads (when configured)
      c) video_jobs (excluding cancelled)
      d) yt_content_ideas (queued/used/published/suggested)
    """
    items: List[Dict[str, Any]] = []
    seen_norm: Set[str] = set()
    published_count = 0
    live_yt_synced = False

    def _add_item(title: str, source: str, hook: str = "", tools: Optional[List[str]] = None) -> None:
        t = (title or "").strip()
        if not t:
            return
        nt = normalize_title_text(t)
        if not nt:
            return
        all_tools = [x for x in (tools or []) if x]
        entities = extract_hero_entities(f"{t} {hook}", extra_tools=all_tools)
        items.append({
            "title": t,
            "norm_title": nt,
            "hook": hook,
            "source": source,
            "tokens": extract_meaningful_tokens(f"{t} {hook}"),
            "entities": entities,
            "is_listicle": _is_listicle_title(t),
        })
        seen_norm.add(nt)

    # a) yt_video_insights
    try:
        ins_res = sb.table("yt_video_insights").select("youtube_video_id, title, published_at").limit(100).execute()
        for row in ins_res.data or []:
            t = (row.get("title") or "").strip()
            if t:
                published_count += 1
                _add_item(t, "yt_video_insights")
    except Exception as exc:
        print(f"[TopicDedup] yt_video_insights read note: {str(exc)[:100]}")

    # b) Live YouTube uploads
    if include_live_youtube:
        live_rows, live_yt_synced = _fetch_live_youtube_titles(sb, timeout_sec=8)
        for lr in live_rows:
            nt = normalize_title_text(lr["title"])
            if nt and nt not in seen_norm:
                published_count += 1
            _add_item(lr["title"], "youtube_live")

    # c) video_jobs (status NOT IN cancelled)
    try:
        jobs_res = (
            sb.table("video_jobs")
            .select("id, status, yt_title, raw_text, storyboard_json")
            .neq("status", "cancelled")
            .order("created_at", desc=True)
            .limit(80)
            .execute()
        )
        for row in jobs_res.data or []:
            if row.get("status") == "failed":
                continue
            sb_json = row.get("storyboard_json") if isinstance(row.get("storyboard_json"), dict) else {}
            meta = sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {}
            res_items = ((meta.get("resource_bundle") or {}).get("items") or []) if isinstance(meta.get("resource_bundle"), dict) else []
            tools = [str(it.get("name") or "").strip() for it in res_items if isinstance(it, dict) and it.get("name")]

            title_cand = (row.get("yt_title") or sb_json.get("title") or "").strip()
            if not title_cand and row.get("raw_text"):
                first_line = str(row["raw_text"]).splitlines()[0]
                title_cand = re.sub(r"^TOPIC:\s*", "", first_line, flags=re.IGNORECASE).strip()[:100]
            if title_cand:
                _add_item(title_cand, "video_jobs", tools=tools)
    except Exception as exc:
        print(f"[TopicDedup] video_jobs read note: {str(exc)[:100]}")

    # d) yt_content_ideas (queued/used/published/recent suggested)
    try:
        ideas_res = (
            sb.table("yt_content_ideas")
            .select("topic_title, angle_brief, hook_options, status")
            .in_("status", ["queued", "used", "published", "suggested"])
            .order("created_at", desc=True)
            .limit(40)
            .execute()
        )
        for row in ideas_res.data or []:
            hooks = row.get("hook_options") or []
            hook_txt = str(hooks[0]) if hooks else ""
            _add_item(
                row.get("topic_title") or "",
                f"yt_content_ideas:{row.get('status', 'suggested')}",
                hook=hook_txt,
            )
    except Exception as exc:
        print(f"[TopicDedup] yt_content_ideas read note: {str(exc)[:100]}")

    # Collect unique covered hero entities
    covered_entities: List[str] = []
    ent_seen: Set[str] = set()
    for it in items:
        for e in it["entities"]:
            if e not in ent_seen:
                ent_seen.add(e)
                covered_entities.append(e)

    return {
        "items": items,
        "covered_entities": covered_entities,
        "live_yt_synced": live_yt_synced,
        "published_count": max(published_count, len([i for i in items if i["source"] in ("yt_video_insights", "youtube_live")])),
    }


def add_candidate_to_ledger(ledger: Dict[str, Any], candidate: Any) -> None:
    """Append an accepted candidate into the in-memory ledger to prevent intra-batch duplicates."""
    title, hook, tools = _unpack_candidate(candidate)
    nt = normalize_title_text(title)
    if not nt:
        return
    entities = extract_hero_entities(f"{title} {hook}", extra_tools=tools)
    ledger.setdefault("items", []).append({
        "title": title,
        "norm_title": nt,
        "hook": hook,
        "source": "accepted_batch",
        "tokens": extract_meaningful_tokens(f"{title} {hook}"),
        "entities": entities,
        "is_listicle": _is_listicle_title(title),
    })
    for e in entities:
        if e not in ledger.setdefault("covered_entities", []):
            ledger["covered_entities"].append(e)


def _unpack_candidate(candidate: Any) -> Tuple[str, str, List[str]]:
    if isinstance(candidate, str):
        return candidate.strip(), "", []
    title = str(
        candidate.get("topic_title")
        or candidate.get("title")
        or ""
    ).strip()
    hooks = candidate.get("hook_options") or []
    hook = str(candidate.get("hook") or (hooks[0] if hooks else "") or "").strip()
    angle = str(candidate.get("angle_brief") or "").strip()
    tools = [str(t).strip() for t in (candidate.get("tools") or []) if str(t).strip()]
    return title, f"{hook} {angle}".strip(), tools


def check_topic_uniqueness(candidate: Any, ledger: Dict[str, Any]) -> Dict[str, Any]:
    """
    Check candidate against the covered-topics ledger using 4 deterministic rules:
      1. Exact / normalized title match
      2. Fuzzy title/topic similarity (SequenceMatcher >= 0.60 title, >= 0.68 title+hook)
      3. Primary hero entity & listicle tool overlap collision
      4. Meaningful token Jaccard overlap (>= 0.42 or >= 3 shared tokens)
    """
    title, hook_and_angle, explicit_tools = _unpack_candidate(candidate)
    norm_cand = normalize_title_text(title)
    cand_tokens = extract_meaningful_tokens(title)
    cand_title_tokens = extract_meaningful_tokens(title)
    cand_entities = extract_hero_entities(f"{title} {hook_and_angle}", extra_tools=explicit_tools)
    cand_is_listicle = _is_listicle_title(title)

    # Known tools across all published/job ledger items for listicle overlap checks
    ledger_all_entities: Set[str] = {
        e for it in ledger.get("items", []) for e in it.get("entities", [])
    }

    for item in ledger.get("items", []):
        it_title = item["title"]
        it_norm = item["norm_title"]

        # Rule 1: Exact / normalized title match
        if norm_cand and norm_cand == it_norm:
            return {
                "is_duplicate": True,
                "reason": "exact_normalized_title_match",
                "matched_title": it_title,
                "score": 1.0,
            }

        # Rule 2: Fuzzy similarity (title & title+hook)
        title_ratio = difflib.SequenceMatcher(None, norm_cand, it_norm).ratio()
        if title_ratio >= 0.60:
            return {
                "is_duplicate": True,
                "reason": "fuzzy_title_similarity",
                "matched_title": it_title,
                "score": round(title_ratio, 3),
            }

        comb_cand = normalize_title_text(f"{title} {hook_and_angle[:100]}")
        comb_item = normalize_title_text(f"{it_title} {item.get('hook', '')[:100]}")
        if comb_cand and comb_item:
            comb_ratio = difflib.SequenceMatcher(None, comb_cand, comb_item).ratio()
            if comb_ratio >= 0.68:
                return {
                    "is_duplicate": True,
                    "reason": "fuzzy_title_hook_similarity",
                    "matched_title": it_title,
                    "score": round(comb_ratio, 3),
                }

        # Rule 3: Primary Hero Entity Collision
        it_entities = item.get("entities") or []
        if cand_entities and it_entities:
            shared_ents = [e for e in cand_entities if e in it_entities]
            if shared_ents:
                # Single-subject pitch colliding on primary hero entity
                if not cand_is_listicle:
                    return {
                        "is_duplicate": True,
                        "reason": f"hero_entity_collision({shared_ents[0]})",
                        "matched_title": it_title,
                        "score": 0.90,
                    }
                # Listicle colliding on >= 2 tools or >= 40% of its tools
                if len(shared_ents) >= 2 or (len(shared_ents) / max(1, len(cand_entities))) >= 0.40:
                    return {
                        "is_duplicate": True,
                        "reason": f"listicle_entity_overlap({','.join(shared_ents[:3])})",
                        "matched_title": it_title,
                        "score": round(len(shared_ents) / max(1, len(cand_entities)), 3),
                    }

        # Listicle theme collision (both are generic listicles or share non-filler title tokens)
        if cand_is_listicle and item.get("is_listicle"):
            it_title_toks = extract_meaningful_tokens(it_title)
            both_generic = (len(cand_title_tokens) <= 1 and len(it_title_toks) <= 1)
            if both_generic or (cand_title_tokens and it_title_toks and len(cand_title_tokens & it_title_toks) >= 1):
                return {
                    "is_duplicate": True,
                    "reason": "listicle_theme_collision",
                    "matched_title": it_title,
                    "score": 0.78,
                }

        # Rule 4: Meaningful token Jaccard overlap or >= 3 shared content tokens
        it_tokens = item.get("tokens") or set()
        if cand_tokens and it_tokens:
            shared = cand_tokens & it_tokens
            union = cand_tokens | it_tokens
            jaccard = len(shared) / max(1, len(union))
            if jaccard >= 0.42 or len(shared) >= 3:
                return {
                    "is_duplicate": True,
                    "reason": f"token_overlap({','.join(sorted(shared)[:4])})",
                    "matched_title": it_title,
                    "score": round(jaccard, 3),
                }

    # Global listicle overlap check across ALL ledger entities
    if cand_is_listicle and cand_entities:
        global_hits = [e for e in cand_entities if e in ledger_all_entities]
        if len(global_hits) >= 2 or (len(global_hits) / max(1, len(cand_entities))) >= 0.40:
            return {
                "is_duplicate": True,
                "reason": f"global_listicle_tool_overlap({','.join(global_hits[:3])})",
                "matched_title": global_hits[0],
                "score": round(len(global_hits) / max(1, len(cand_entities)), 3),
            }

    return {
        "is_duplicate": False,
        "reason": "unique",
        "matched_title": "",
        "score": 0.0,
    }
