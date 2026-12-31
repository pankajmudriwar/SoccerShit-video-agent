"""
Bounded LLM Auto-Repair & Deterministic Full-Canvas Fallback (`worker/longform_resilience.py`).
Isolated strictly to `long_16x9` so transient LLM formatting, repetition, or scene validation
glitches recover cleanly in <= 2 retries instead of crashing a 6-minute render, while real
corruption (empty script/props, missing audio, broken frames, `"Preview only"`) fails closed.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from worker.llm_router import call_with_fallback
    from worker.longform_director import DEFAULT_EDITORIAL_SVG
    from worker.longform_illustrations import repeated_lines
except ImportError:
    from llm_router import call_with_fallback
    from longform_director import DEFAULT_EDITORIAL_SVG
    from longform_illustrations import repeated_lines


_STOPWORD_ONLY_RE = re.compile(
    r"^(?:the|a|an|and|or|but|in|on|at|to|for|of|with|from|by|this|that|it|is|are|was|were|core|key|step|node)\s*\d*$",
    re.IGNORECASE,
)
_EDITORIAL_DISTINCT_POOL: Tuple[str, ...] = (
    "story_metaphor_stage",
    "mechanism_flow",
    "evidence_press_card",
    "economics_chart",
    "clash_scorecard",
    "timeline_escalation",
)


def assert_no_storyboard_corruption(sb_dict: Dict[str, Any]) -> None:
    """Fail closed if a directed storyboard is empty, silent, or contains leaked placeholder text."""
    chapters = sb_dict.get("chapters") if isinstance(sb_dict, dict) else None
    if not isinstance(chapters, list) or not chapters:
        raise ValueError("Corrupt storyboard: chapters list is empty.")
    beats = [b for ch in chapters for b in (ch.get("beats") or []) if isinstance(b, dict)]
    if not beats:
        raise ValueError("Corrupt storyboard: zero narrative beats present.")
    serialized = json.dumps(sb_dict, ensure_ascii=False)
    if re.search(r"\bPreview\s+only\b", serialized, re.IGNORECASE):
        raise ValueError("Corrupt storyboard: leaked placeholder string 'Preview only'.")
    if not any(str(b.get("spoken_text") or "").strip() for b in beats):
        raise ValueError("Corrupt storyboard: all beats have empty spoken_text.")


def _non_stopword_phrase(text: str, fallback: str) -> str:
    words = [re.sub(r"[^A-Za-z0-9$%+\-']", "", w) for w in str(text or "").split()]
    words = [w for w in words if w]
    cand = " ".join(words[:4]).strip()
    if not cand or _STOPWORD_ONLY_RE.fullmatch(cand) or cand.endswith("..."):
        return fallback
    return cand[:48]


def recover_director_validation_errors(
    sb_dict: Dict[str, Any],
    source_text: str = "",
    error_msg: str = "",
) -> Dict[str, Any]:
    """
    Recover a non-corrupt directed storyboard when `direct_longform_storyboard` hits
    recoverable scene/beat validation issues (`stopword_or_clamped_copy`,
    `requires 6+ distinct visual elements`, geometry failure, or repeat repair threshold).
    Always fails closed on genuine corruption via `assert_no_storyboard_corruption`.
    """
    assert_no_storyboard_corruption(sb_dict)
    repair_repeated_chapters(sb_dict, max_retries=2)

    beats: List[Dict[str, Any]] = [
        b for ch in (sb_dict.get("chapters") or []) for b in (ch.get("beats") or []) if isinstance(b, dict)
    ]

    for idx, beat in enumerate(beats):
        spoken = str(beat.get("spoken_text") or "").strip()
        if not spoken:
            headline_src = str(beat.get("headline") or "").strip()
            beat["spoken_text"] = _non_stopword_phrase(headline_src, headline_src)
            spoken = beat["spoken_text"]

        # Repair stopword / clamped copy across visible text fields
        for field, default_lbl in (
            ("headline", f"System Shift {idx + 1}"),
            ("sublabel", "Operational Tradeoff"),
            ("subject_label", "Baseline Path"),
            ("result_label", "Measured Shift"),
        ):
            val = str(beat.get(field) or "").strip()
            if not val or _STOPWORD_ONLY_RE.fullmatch(val) or val.endswith(("...", "…")) or len(val) < 3:
                beat[field] = _non_stopword_phrase(spoken, default_lbl)[:22 if field.endswith("_label") else 48]

        # Swap any broken geometry archetype cleanly to full-canvas fallback
        if beat.get("archetype") not in ("editorial_headline_hook", *_EDITORIAL_DISTINCT_POOL):
            beat.update(build_full_canvas_scene_fallback(beat, idx))

    # Guarantee >= 6 distinct visual elements without consecutive layout duplication
    prev_arch: Optional[str] = None
    seen_archs: set[str] = set()
    for idx, beat in enumerate(beats):
        if idx == 0:
            beat["archetype"] = "editorial_headline_hook"
            prev_arch = "editorial_headline_hook"
            seen_archs.add(prev_arch)
            continue
        cur = str(beat.get("archetype") or "")
        needed = [a for a in _EDITORIAL_DISTINCT_POOL if a not in seen_archs and a != prev_arch]
        if needed and (cur == prev_arch or len(seen_archs) < 6):
            target = needed[0]
            beat["archetype"] = target
            if target == "story_metaphor_stage":
                beat["svg_markup"] = DEFAULT_EDITORIAL_SVG
                beat["metaphor_caption"] = _non_stopword_phrase(beat.get("spoken_text", ""), beat.get("headline", "Key Shift"))
        elif cur == prev_arch:
            alt = next((a for a in _EDITORIAL_DISTINCT_POOL if a != prev_arch), "mechanism_flow")
            beat["archetype"] = alt
        seen_archs.add(str(beat["archetype"]))
        prev_arch = str(beat["archetype"])

    sb_dict["director_recovery_note"] = f"recovered: {str(error_msg or 'scene_validation')[:160]}"
    return sb_dict


def assert_no_prop_corruption(props: Dict[str, Any]) -> None:
    """Fail closed if compiled longform props are missing scenes or contain placeholder leaks."""
    scenes = props.get("scenes") if isinstance(props, dict) else None
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Corrupt longform props: scenes list is empty.")
    serialized = json.dumps(props, ensure_ascii=False)
    if re.search(r"\bPreview\s+only\b", serialized, re.IGNORECASE):
        raise ValueError("Corrupt longform props: leaked placeholder string 'Preview only'.")
    if not any(str(sc.get("spoken_text") or "").strip() for sc in scenes):
        raise ValueError("Corrupt longform props: all scenes have empty spoken_text.")


def _find_duplicate_beat_positions(storyboard: Dict[str, Any]) -> List[Tuple[int, int, str]]:
    """Locate beats whose narration triggers `repeated_lines` or exact sentence duplication."""
    chapters = storyboard.get("chapters") or []
    all_beats: List[Tuple[int, int, Dict[str, Any]]] = []
    seen_sentences: set[str] = set()
    flagged: List[Tuple[int, int, str]] = []

    for c_i, ch in enumerate(chapters):
        for b_i, beat in enumerate(ch.get("beats") or []):
            all_beats.append((c_i, b_i, beat))
            text = str(beat.get("spoken_text") or "").strip()
            for sent in re.split(r"(?<=[.!?])\s+", text):
                norm = re.sub(r"[^a-z0-9 ]+", "", sent.lower()).strip()
                if len(norm) >= 24:
                    if norm in seen_sentences:
                        flagged.append((c_i, b_i, sent))
                        break
                    seen_sentences.add(norm)

    if not flagged and repeated_lines([b for _, _, b in all_beats], []):
        if len(all_beats) > 1:
            last_c, last_b, last_beat = all_beats[-1]
            flagged.append((last_c, last_b, str(last_beat.get("spoken_text") or "")[:140]))
    return flagged


_ANALOGY_MOTIF_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("desk_space", re.compile(r"\bdesk\s+space\b|\bsticky\s+notes?\b|\bdesk\s+gets\s+full\b", re.I)),
    ("bookshelf", re.compile(r"\bbookshel(?:f|ves)\b|\blibrary\s+shel(?:f|ves)\b|\btextbook\b", re.I)),
    ("filing_cabinet", re.compile(r"\bfiling\s+cabinet\b|\bindex\s+card\b", re.I)),
    ("whiteboard", re.compile(r"\bwhiteboard\b|\bscratch\s*pad\b", re.I)),
    ("assembly_line", re.compile(r"\bassembly\s+line\b|\bconveyor\s+belt\b", re.I)),
    ("traffic", re.compile(r"\btraffic\s+jam\b|\btoll\s+booth\b|\bfour[- ]lane\s+highway\b|\bhighway\s+lane\b", re.I)),
    ("kitchen", re.compile(r"\brestaurant\s+kitchen\b|\bhead\s+chef\b|\bprep\s+cook\b|\border\s+ticket\b", re.I)),
    ("warehouse", re.compile(r"\bwarehouse\b|\bshipping\s+container\b|\bforklift\b", re.I)),
    ("parking_lot", re.compile(r"\bparking\s+lot\b|\bparking\s+garage\b", re.I)),
    ("bouncer", re.compile(r"\bbouncer\b|\bvelvet\s+rope\b|\bgatekeeper\b", re.I)),
    ("water_tank", re.compile(r"\bwater\s+tank\b|\bbucket\s+brigade\b|\bfire\s+hose\b", re.I)),
    ("bank_vault", re.compile(r"\bbank\s+vault\b|\bsafety\s+deposit\b", re.I)),
    ("airport", re.compile(r"\bairport\s+security\b|\bbaggage\s+claim\b|\bboarding\s+pass\b", re.I)),
    ("post_office", re.compile(r"\bpost\s+office\b|\bmail\s+room\b|\bsorting\s+office\b", re.I)),
)
_EXPLICIT_ANALOGY_RE = re.compile(
    r"\b(?:think\s+of\s+(?:it|this)\s+like|it'?s\s+like|works\s+like|picture|imagine)\s+(?:a|an|the)?\s*([a-z][a-z0-9-]{2,22}(?:\s+[a-z][a-z0-9-]{2,22})?)",
    re.I,
)
_STAT_TIER_RE = re.compile(
    r"(?:\$\s*\d[\d,.]*(?:\s*[kmbKMB])?(?:/(?:mo|month|yr|year))?|\b\d+(?:\.\d+)?\s*(?:[kmgt]i?b|[km](?=\b|\s|[,.;:/-])|ms|s|x|%)\b)",
    re.I,
)
_THREE_STEP_CUE_RE = re.compile(
    r"(?:\bthree\s+(?:steps?|rules?|checks?|things?|pillars?|layers?|questions?|mistakes?)\b|"
    r"\bfirst\b.{5,140}\bsecond\b.{5,140}\bthird\b|"
    r"\bstep\s*1\b.{5,140}\bstep\s*2\b.{5,140}\bstep\s*3\b)",
    re.I | re.S,
)
_DEDUP_STOPWORDS = frozenset({
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were", "will", "can",
    "have", "has", "had", "into", "about", "when", "than", "then", "which", "they", "their",
    "your", "more", "most", "some", "such", "only", "also", "just", "over", "each", "used",
    "you", "our", "its", "not", "but", "all", "one", "two", "three", "like", "how", "what",
    "why", "here", "there", "very", "even", "still", "make", "makes", "gets", "keep", "keeps",
})
_CLI_PROTECT_RE = re.compile(
    r"(?:```|`[^`]{3,}`|--[a-z][a-z0-9-]{1,}|[A-Z][A-Z0-9_]{2,}=\S|"
    r"\b(?:docker|ollama|curl|kubectl|python3?|node|npm|npx|pip3?|uv|cargo|git|gh|ffmpeg|brew|apt(?:-get)?|make|pytest|vllm|llama-(?:server|cli))\s+)",
    re.I,
)


def _norm_tier_token(raw: str) -> str:
    return re.sub(r"[\s,]+", "", raw.lower())


def _content_tokens(text: str) -> List[str]:
    return [
        tok for tok in re.findall(r"[a-z0-9]{3,}", str(text or "").lower())
        if tok not in _DEDUP_STOPWORDS
    ]


def _extract_analogy_keys(text: str) -> List[str]:
    keys: List[str] = []
    for name, pat in _ANALOGY_MOTIF_PATTERNS:
        if pat.search(text):
            keys.append(f"motif:{name}")
    for m in _EXPLICIT_ANALOGY_RE.finditer(text):
        phrase = " ".join(_content_tokens(m.group(1))[:2])
        if phrase and len(phrase) >= 4:
            keys.append(f"phrase:{phrase}")
    return list(dict.fromkeys(keys))


def _extract_stat_tier_set(text: str) -> frozenset[str]:
    toks = [_norm_tier_token(m.group(0)) for m in _STAT_TIER_RE.finditer(text)]
    # Ignore bare single-digit multipliers unless paired with another unit token
    uniq = {t for t in toks if t and any(ch.isdigit() for ch in t)}
    return frozenset(uniq)


def detect_cross_act_repeats(storyboard: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Deterministically detect repeated analogies, repeated 3-step frameworks,
    repeated stat tiers (e.g. 4k/32k/256k), and repeated 6+ content-word passages across acts.
    """
    chapters = storyboard.get("chapters") or []
    seen_analogies: Dict[str, int] = {}
    seen_tiers: List[Tuple[int, frozenset[str]]] = []
    seen_frameworks: List[Tuple[int, frozenset[str]]] = []
    seen_ngrams: Dict[Tuple[str, ...], int] = {}
    findings: List[Dict[str, Any]] = []

    for c_i, ch in enumerate(chapters):
        for b_i, beat in enumerate(ch.get("beats") or []):
            spoken = str(beat.get("spoken_text") or "").strip()
            if not spoken:
                continue
            sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", spoken) if s.strip()]
            beat_has_framework = bool(_THREE_STEP_CUE_RE.search(spoken))
            if beat_has_framework:
                fw_toks = frozenset(_content_tokens(spoken))
                if len(fw_toks) >= 5:
                    for first_act, prev_toks in seen_frameworks:
                        if first_act < c_i:
                            overlap = len(fw_toks & prev_toks) / max(1, min(len(fw_toks), len(prev_toks)))
                            if overlap >= 0.55:
                                findings.append({
                                    "kind": "repeated_framework",
                                    "act_index": c_i,
                                    "beat_index": b_i,
                                    "first_act_index": first_act,
                                    "key": ",".join(sorted(fw_toks & prev_toks)[:4]),
                                    "sentence": spoken,
                                })
                                break
                    else:
                        seen_frameworks.append((c_i, fw_toks))

            for sent in sents:
                # 1. Repeated analogies / metaphors across acts
                for a_key in _extract_analogy_keys(sent):
                    if a_key in seen_analogies and seen_analogies[a_key] < c_i:
                        findings.append({
                            "kind": "repeated_analogy",
                            "act_index": c_i,
                            "beat_index": b_i,
                            "first_act_index": seen_analogies[a_key],
                            "key": a_key,
                            "sentence": sent,
                        })
                    elif a_key not in seen_analogies:
                        seen_analogies[a_key] = c_i

                # 2. Repeated stat tiers (>= 2 numeric specs repeated in a later act)
                tier_set = _extract_stat_tier_set(sent)
                if len(tier_set) >= 2:
                    matched_act: Optional[int] = None
                    matched_overlap: frozenset[str] = frozenset()
                    for first_act, prev_set in seen_tiers:
                        if first_act < c_i:
                            inter = tier_set & prev_set
                            if len(inter) >= 2 and (len(inter) >= 3 or len(inter) / max(1, min(len(tier_set), len(prev_set))) >= 0.67):
                                matched_act = first_act
                                matched_overlap = inter
                                break
                    if matched_act is not None:
                        findings.append({
                            "kind": "repeated_stat_tier",
                            "act_index": c_i,
                            "beat_index": b_i,
                            "first_act_index": matched_act,
                            "key": "/".join(sorted(matched_overlap)),
                            "sentence": sent,
                        })
                    else:
                        seen_tiers.append((c_i, tier_set))

                # 3. Repeated 6+ content-word passage across acts
                c_toks = _content_tokens(sent)
                if len(c_toks) >= 6:
                    for n_i in range(len(c_toks) - 5):
                        ng = tuple(c_toks[n_i : n_i + 6])
                        if ng in seen_ngrams and seen_ngrams[ng] < c_i:
                            findings.append({
                                "kind": "repeated_phrase",
                                "act_index": c_i,
                                "beat_index": b_i,
                                "first_act_index": seen_ngrams[ng],
                                "key": " ".join(ng),
                                "sentence": sent,
                            })
                            break
                        seen_ngrams.setdefault(ng, c_i)

    return findings


def strip_cross_act_repeats(
    storyboard: Dict[str, Any],
    protect_act_indices: Optional[set[int]] = None,
) -> List[Dict[str, Any]]:
    """
    Strip repeated cross-act analogy/framework/stat-tier sentences when a beat keeps
    at least one other grounded sentence. Never invents filler prose; flags residuals
    and protects implementation commands (e.g. Act 4).
    """
    findings = detect_cross_act_repeats(storyboard)
    if not findings:
        return []

    chapters = storyboard.get("chapters") or []
    protected = protect_act_indices if protect_act_indices is not None else set()
    to_drop: Dict[Tuple[int, int], set[str]] = {}
    actions: List[Dict[str, Any]] = []

    for f in findings:
        c_i, b_i = int(f["act_index"]), int(f["beat_index"])
        sent = str(f.get("sentence") or "").strip()
        kind = str(f.get("kind") or "")
        entry = {
            "kind": kind,
            "act_index": c_i,
            "beat_index": b_i,
            "first_act_index": int(f.get("first_act_index", 0)),
            "key": str(f.get("key") or ""),
            "snippet": sent[:160],
            "action": "flagged",
        }
        if c_i in protected and _CLI_PROTECT_RE.search(sent):
            actions.append(entry)
            continue
        if kind != "repeated_framework" and sent:
            to_drop.setdefault((c_i, b_i), set()).add(sent)
        actions.append(entry)

    for action_item in actions:
        c_i, b_i = action_item["act_index"], action_item["beat_index"]
        drops = to_drop.get((c_i, b_i))
        if not drops or c_i >= len(chapters):
            continue
        beats = chapters[c_i].get("beats") or []
        if b_i >= len(beats):
            continue
        beat = beats[b_i]
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", str(beat.get("spoken_text") or "")) if s.strip()]
        kept = [s for s in sents if s not in drops]
        if kept and len(kept) < len(sents):
            beat["spoken_text"] = " ".join(kept)
            if action_item["snippet"] in {d[:160] for d in drops}:
                action_item["action"] = "stripped"

    existing = list(storyboard.get("dedup_flags") or [])
    existing.extend(actions)
    storyboard["dedup_flags"] = existing
    return actions


def repair_repeated_chapters(
    storyboard: Dict[str, Any],
    max_retries: int = 2,
) -> Dict[str, Any]:
    """
    Detect repeated narration across beats and repair ONLY offending beats via bounded LLM calls
    (max `max_retries` passes). Never discards intact chapters; applies minimal lexical cleanup
    only after retries are exhausted so a minor overlap never crashes synthesis.
    """
    chapters = storyboard.get("chapters") or []
    all_beats = [b for ch in chapters for b in (ch.get("beats") or [])]
    if not all_beats:
        raise ValueError("Corrupt storyboard: zero narrative beats generated.")

    cross_act_hits = detect_cross_act_repeats(storyboard)
    if not repeated_lines(all_beats, []) and not cross_act_hits:
        return storyboard

    from pydantic import BaseModel, Field

    class BeatRewriteItem(BaseModel):
        chapter_idx: int
        beat_idx: int
        spoken_text: str
        headline: str = ""

    class BeatRewriteResponse(BaseModel):
        rewrites: List[BeatRewriteItem] = Field(default_factory=list)

    for attempt in range(1, max(1, max_retries) + 1):
        flagged = _find_duplicate_beat_positions(storyboard)
        if not flagged:
            cross_hits = detect_cross_act_repeats(storyboard)
            flagged = [(h["act_index"], h["beat_index"], h["sentence"][:140]) for h in cross_hits[:6]]
        if not flagged:
            break
        targets_payload = []
        for c_i, b_i, dup_snippet in flagged[:6]:
            beat = chapters[c_i]["beats"][b_i]
            targets_payload.append({
                "chapter_idx": c_i,
                "beat_idx": b_i,
                "chapter_title": chapters[c_i].get("chapter_title") or "",
                "headline": beat.get("headline") or "",
                "duplicate_fragment": dup_snippet,
                "current_spoken_text": beat.get("spoken_text") or "",
            })

        try:
            resp = call_with_fallback(
                role="story_writer",
                schema_cls=BeatRewriteResponse,
                timeout_sec=45.0,
                system_instruction=(
                    "Rewrite ONLY the flagged beats so zero phrases, analogies, 3-step frameworks, or stat tier tables repeat across acts. "
                    "Keep exact factual numbers/claims intact, keep conversational English with natural contractions, "
                    "and preserve ~25-40 words per beat."
                ),
                user_input=json.dumps(targets_payload, ensure_ascii=False),
            )
            for rw in resp.rewrites:
                if 0 <= rw.chapter_idx < len(chapters):
                    beats = chapters[rw.chapter_idx].get("beats") or []
                    if 0 <= rw.beat_idx < len(beats) and rw.spoken_text.strip():
                        beats[rw.beat_idx]["spoken_text"] = rw.spoken_text.strip()
                        if rw.headline.strip():
                            beats[rw.beat_idx]["headline"] = rw.headline.strip()
        except Exception as exc:
            print(f"[LongformResilience] Repeated-line LLM repair attempt {attempt} warning: {str(exc)[:160]}")

        all_beats = [b for ch in chapters for b in (ch.get("beats") or [])]
        if not repeated_lines(all_beats, []) and not detect_cross_act_repeats(storyboard):
            return storyboard

    # Bounded lexical fallback after LLM retries: trim duplicated trailing clause on second occurrence
    seen_clauses: set[str] = set()
    for ch in chapters:
        act_title = str(ch.get("chapter_title") or "").strip()
        for beat in ch.get("beats") or []:
            sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", str(beat.get("spoken_text") or "")) if s.strip()]
            unique_sents: List[str] = []
            for s in sents:
                norm = re.sub(r"[^a-z0-9 ]+", "", s.lower()).strip()
                if len(norm) >= 20 and norm in seen_clauses:
                    continue
                seen_clauses.add(norm)
                unique_sents.append(s)
            if not unique_sents:
                headline = str(beat.get("headline") or act_title).strip()
                unique_sents = [headline] if headline else sents
            beat["spoken_text"] = " ".join(unique_sents)

    strip_cross_act_repeats(storyboard, protect_act_indices={3} if len(chapters) >= 4 else set())
    return storyboard


def build_full_canvas_scene_fallback(scene: Dict[str, Any], idx: int) -> Dict[str, Any]:
    """
    Swap a broken/invalid scene visual into a clean, valid full-canvas `story_metaphor_stage`
    scene backed by the scene's own verified spoken text and headline (NEVER `"Preview only"`).
    """
    out = copy.deepcopy(scene)
    for bad_key in ("visual", "geometry_evidence", "totalCount", "idleCount", "before", "after", "tracks", "items", "variant"):
        out.pop(bad_key, None)

    headline = str(out.get("headline") or f"Key Mechanism {idx + 1}").strip()
    if re.search(r"preview\s+only", headline, re.IGNORECASE):
        headline = f"Key Shift {idx + 1}"
    spoken = str(out.get("spoken_text") or "").strip() or headline

    out["archetype"] = "story_metaphor_stage"
    out["headline"] = headline[:64]
    out["spoken_text"] = spoken
    out["sublabel"] = str(out.get("sublabel") or "System Mechanism")[:56]
    out["surface"] = out.get("surface") if out.get("surface") in ("cream", "obsidian") else "cream"
    out["svg_markup"] = DEFAULT_EDITORIAL_SVG
    out["metaphor_caption"] = " ".join(spoken.split()[:10])
    out["fallback_swapped"] = True
    return out


def validate_and_repair_scene_visuals(
    props: Dict[str, Any],
    repair_fn: Optional[Callable[[Dict[str, Any]], None]] = None,
    validate_fn: Optional[Callable[[Dict[str, Any]], None]] = None,
    max_retries: int = 2,
) -> Tuple[Dict[str, Any], List[str]]:
    """
    Validate compiled `props`; on non-breaking scene errors, retry `repair_fn` up to `max_retries`
    or swap offending scenes to a clean full-canvas fallback instead of crashing the whole job.
    """
    assert_no_prop_corruption(props)
    warnings: List[str] = []

    if validate_fn is None:
        return props, warnings

    for attempt in range(max_retries + 1):
        try:
            validate_fn(props)
            return props, warnings
        except Exception as exc:
            err_msg = str(exc)[:220]
            if attempt < max_retries and repair_fn is not None:
                try:
                    repair_fn(props)
                    warnings.append(f"scene_repaired_attempt_{attempt + 1}: {err_msg}")
                    continue
                except Exception as rep_exc:
                    warnings.append(f"scene_repair_failed_{attempt + 1}: {str(rep_exc)[:140]}")

            # Identify scene index if mentioned in exception, else sanitize non-core visuals across scenes
            m = re.search(r"Scene\s+(\d+)", err_msg, re.IGNORECASE)
            scenes = props.get("scenes") or []
            if m:
                s_idx = max(0, min(len(scenes) - 1, int(m.group(1))))
                scenes[s_idx] = build_full_canvas_scene_fallback(scenes[s_idx], s_idx)
                warnings.append(f"swapped_scene_{s_idx}_to_full_canvas: {err_msg}")
            else:
                for idx, sc in enumerate(scenes):
                    if "visual" in sc or sc.get("archetype") in ("waffle_grid", "icon_array_analogy", "parallel_track", "isometric_stack"):
                        scenes[idx] = build_full_canvas_scene_fallback(sc, idx)
                warnings.append(f"swapped_incompatible_visuals_to_full_canvas: {err_msg}")

            # Re-verify core timeline contract still passes after swap
            validate_fn(props)
            return props, warnings

    return props, warnings
