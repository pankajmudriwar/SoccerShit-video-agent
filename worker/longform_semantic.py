"""Long-form storyboard contract. No token-derived diagram labels."""
import json
import re
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator
from worker.longform_progression import GEOMETRY, PRO
from worker.longform_preflight import compact_word_boundary


class Detail(BaseModel):
    label: str = Field(min_length=1,max_length=24)
    detail: str = Field(min_length=1,max_length=42)

    @field_validator("label", mode="before")
    @classmethod
    def _clamp_label(cls, value: Any) -> Any:
        return compact_word_boundary(value, 24) if isinstance(value, str) else value

    @field_validator("detail", mode="before")
    @classmethod
    def _clamp_detail(cls, value: Any) -> Any:
        return compact_word_boundary(value, 42) if isinstance(value, str) else value


class Visual(BaseModel):
    concept: str = Field(min_length=3,max_length=46)
    objective: str = Field(min_length=8,max_length=120)
    kind: Literal["architecture","process","metric","comparison","code","terminal","history","evidence","takeaway","cta"]
    basis: Literal["source","illustration","hypothesis"]
    quote: str
    rows: list[Detail] = Field(min_length=2,max_length=4)

    @field_validator("concept", mode="before")
    @classmethod
    def _clamp_concept(cls, value: Any) -> Any:
        return compact_word_boundary(value, 46) if isinstance(value, str) else value


class Batch(BaseModel):
    visuals: list[Visual]


_DRAMATIC_PCT_RE = re.compile(r"(?<![\w$])[+-]?\d{1,4}(?:,\d{3})*(?:\.\d+)?%")
_DRAMATIC_CURRENCY_RE = re.compile(
    r"\$\s*\d{1,3}(?:,\d{3})*(?:\.\d+)?(?:\s*[kKmMbB])?(?:\s*/\s*(?:mo|month|yr|year|hr|hour|day))?"
)
_DRAMATIC_MULTIPLIER_RE = re.compile(
    r"(?<![\w$])\d{1,4}(?:\.\d+)?\s*[x×](?=\s|$|[.,;:!?)\]-])"
)
_QTY_VERIFY_RE = re.compile(
    r"(?:\$|(?<![\w$])[+-]?)\d[\d,.]*(?:\s*(?:[KMGT]i?B|ms|s|edits/s|%|/mo|/month|/yr|/year|x|×)(?!\w)|%)?"
)


def _norm_stat_blob(text: str) -> str:
    return re.sub(r"[\s,]+", "", str(text or "").lower())


def _stat_is_grounded(stat: str, source: str, kind: str) -> bool:
    src_raw = str(source or "")
    if not src_raw.strip():
        return True
    src_compact = _norm_stat_blob(src_raw)
    stat_compact = _norm_stat_blob(stat)
    if stat_compact and stat_compact in src_compact:
        return True
    num_m = re.search(r"\d+(?:\.\d+)?", stat.replace(",", ""))
    if not num_m:
        return True
    num = num_m.group(0)
    src_low = src_raw.lower().replace(",", "")
    if kind == "percent":
        return bool(re.search(rf"(?<![\w.])[+-]?{re.escape(num)}\s*(?:%|percent)\b", src_low))
    if kind == "currency":
        return bool(re.search(rf"(?:\$\s*{re.escape(num)}|\b{re.escape(num)}\s*(?:dollars?|usd)\b)", src_low))
    if kind == "multiplier":
        return bool(re.search(rf"(?<![\w.]){re.escape(num)}\s*(?:x|×|times)\b", src_low))
    return False


def find_ungrounded_dramatic_stats(text: str, source: str) -> list[str]:
    """Return dramatic stats (percentages, currency amounts, multipliers) absent from source."""
    if not str(source or "").strip() or not str(text or "").strip():
        return []
    flagged: list[str] = []
    seen: set[str] = set()
    for kind, pattern in (
        ("percent", _DRAMATIC_PCT_RE),
        ("currency", _DRAMATIC_CURRENCY_RE),
        ("multiplier", _DRAMATIC_MULTIPLIER_RE),
    ):
        for m in pattern.finditer(text):
            raw = m.group(0).strip()
            key = _norm_stat_blob(raw)
            if key in seen:
                continue
            seen.add(key)
            if not _stat_is_grounded(raw, source, kind):
                flagged.append(raw)
    return flagged


def _resolve_evidence_source(source: str = "", evidence_bundle: Any = None) -> tuple[str, Any]:
    if evidence_bundle is not None and hasattr(evidence_bundle, "combined_source_text"):
        return evidence_bundle.combined_source_text(), evidence_bundle
    return str(source or ""), None


_UNITLESS_NUMERIC_WORD_RE = re.compile(
    r"(?i)\b(?:(?:one|two|three|four|five|six|seven|eight|nine)[\s-]+hundred(?:[\s-]+(?:and[\s-]+)?)?)?"
    r"(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[\s-]+(?:one|two|three|four|five|six|seven|eight|nine))?\b"
    r"|\b(?:ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)\b"
)
_EXPLICIT_UNIT_RE = re.compile(
    r"(?i)(?:[KMGT]i?B|gibibytes?|gigabytes?|mebibytes?|megabytes?|ms|milliseconds?|sec(?:onds?)?|s|min(?:utes?)?|hrs?|hours?|%|percent|\$|usd|tokens?|context|edits/s|req/s|fps|hz|ghz|k|m|b|x|×)\b"
)


def _collapse_ws(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _source_sentences(source: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", str(source or "").strip())
    return [part.strip() for part in parts if len(part.strip()) >= 12]


def ground_verbatim_quote(quote: str, spoken: str, source: str) -> str:
    """Replace a non-verbatim model quote with a real source passage when one exists."""
    source_text = str(source or "")
    quote_text = str(quote or "").strip()
    if len(quote_text) >= 12 and quote_text in source_text:
        return quote_text

    collapsed_source = _collapse_ws(source_text)
    collapsed_quote = _collapse_ws(quote_text)
    if len(collapsed_quote) >= 12 and collapsed_quote in collapsed_source:
        # Recover the original source span when only whitespace differs.
        needle = collapsed_quote
        compact_map: list[int] = []
        collapsed_chars: list[str] = []
        prev_space = False
        for idx, ch in enumerate(source_text):
            if ch.isspace():
                if collapsed_chars and not prev_space:
                    collapsed_chars.append(" ")
                    compact_map.append(idx)
                prev_space = True
                continue
            collapsed_chars.append(ch)
            compact_map.append(idx)
            prev_space = False
        collapsed_joined = "".join(collapsed_chars).strip()
        start = collapsed_joined.find(needle)
        if start >= 0 and compact_map:
            # compact_map aligns to collapsed_chars before strip; rebuild without leading spaces.
            lead = 0
            while lead < len(collapsed_chars) and collapsed_chars[lead] == " ":
                lead += 1
            orig_start = compact_map[min(lead + start, len(compact_map) - 1)]
            orig_end = compact_map[min(lead + start + len(needle) - 1, len(compact_map) - 1)] + 1
            recovered = source_text[orig_start:orig_end].strip()
            if len(recovered) >= 12 and recovered in source_text:
                return recovered

    spoken_tokens = set(re.findall(r"[A-Za-z0-9]{3,}", str(spoken or "").lower()))
    best = ""
    best_score = 0
    for sentence in _source_sentences(source_text):
        if sentence not in source_text:
            continue
        tokens = set(re.findall(r"[A-Za-z0-9]{3,}", sentence.lower()))
        score = len(tokens & spoken_tokens)
        if score > best_score:
            best_score = score
            best = sentence
    if best_score >= 1 and best:
        return best
    sentences = _source_sentences(source_text)
    if sentences and sentences[0] in source_text:
        return sentences[0]
    return quote_text


def expand_quote_for_architecture_labels(quote: str, labels: list[str], source: str) -> str:
    """Widen a verbatim quote so architecture labels that exist in source are covered."""
    source_text = str(source or "")
    quote_text = str(quote or "").strip()
    needed = [str(lab or "").strip() for lab in labels if str(lab or "").strip()]
    if not needed or not source_text:
        return quote_text
    missing = [lab for lab in needed if lab.casefold() not in quote_text.casefold()]
    if not missing:
        return quote_text
    low = source_text.casefold()
    spans: list[tuple[int, int]] = []
    for lab in missing:
        idx = low.find(lab.casefold())
        if idx < 0:
            return quote_text
        spans.append((idx, idx + len(lab)))
    if quote_text and quote_text in source_text:
        q0 = source_text.find(quote_text)
        spans.append((q0, q0 + len(quote_text)))
    start = min(item[0] for item in spans)
    end = max(item[1] for item in spans)
    left = source_text.rfind(".", 0, start)
    right = source_text.find(".", end)
    start = 0 if left < 0 else left + 1
    end = len(source_text) if right < 0 else right + 1
    excerpt = source_text[start:end].strip()
    if (
        len(excerpt) >= 12
        and excerpt in source_text
        and all(lab.casefold() in excerpt.casefold() for lab in needed)
    ):
        return excerpt
    return quote_text


def repair_architecture_rows(visual: Visual, source: str) -> Visual:
    """Keep architecture labels grounded in the quote or verified source."""
    if visual.kind != "architecture":
        return visual
    source_text = str(source or "")
    quote = visual.quote
    used = {row.label.strip().casefold() for row in visual.rows}
    repaired_rows = []
    changed = False
    source_terms = [
        term for term in re.findall(r"[A-Za-z][A-Za-z0-9+./-]{2,}", quote or source_text)
        if term.casefold() not in {"the", "and", "for", "with", "from", "that", "this"}
        and term.casefold() not in _FALLBACK_META
    ]
    for row in visual.rows:
        label = row.label.strip()
        grounded = label.casefold() in quote.casefold() or label.casefold() in source_text.casefold()
        if grounded and label.casefold() not in _FALLBACK_META:
            repaired_rows.append(row)
            continue
        replacement = ""
        for term in source_terms:
            candidate = term[:24]
            if candidate.casefold() not in used and candidate.casefold() != row.detail.strip().casefold():
                replacement = candidate
                break
        if not replacement:
            repaired_rows.append(row)
            continue
        used.add(replacement.casefold())
        repaired_rows.append(row.model_copy(update={"label": replacement}))
        changed = True
    if not changed:
        return visual
    return visual.model_copy(update={"rows": repaired_rows})


def expand_quote_for_literal_details(quote: str, details: list[str], source: str) -> str:
    """Widen a verbatim quote so code/terminal/evidence details that exist in source are covered."""
    source_text = str(source or "")
    quote_text = str(quote or "").strip()
    needed = [str(item or "").strip() for item in details if str(item or "").strip()]
    if not needed or not source_text:
        return quote_text
    missing = [item for item in needed if item not in quote_text and item in source_text]
    if not missing:
        return quote_text
    spans: list[tuple[int, int]] = []
    for item in missing:
        idx = source_text.find(item)
        spans.append((idx, idx + len(item)))
    if quote_text and quote_text in source_text:
        q0 = source_text.find(quote_text)
        spans.append((q0, q0 + len(quote_text)))
    start = min(item[0] for item in spans)
    end = max(item[1] for item in spans)
    excerpt = source_text[start:end].strip()
    grounded_needed = [item for item in needed if item in source_text]
    if len(excerpt) >= 12 and excerpt in source_text and all(item in excerpt for item in grounded_needed):
        return excerpt
    return quote_text


def repair_literal_rows(visual: Visual, source: str) -> Visual:
    """Replace code/terminal/evidence details that are not literal source excerpts."""
    if visual.kind not in ("code", "terminal", "evidence"):
        return visual
    quote = visual.quote or ""
    source_text = str(source or "")
    repaired_rows = []
    changed = False
    fallback = ""
    for token in re.findall(r"[A-Za-z0-9_./:-]{3,}", quote or source_text):
        if token in quote:
            fallback = token[:42]
            break
    for row in visual.rows:
        detail = row.detail.strip()
        if detail and detail in quote:
            repaired_rows.append(row)
            continue
        if detail and detail in source_text:
            repaired_rows.append(row)
            continue
        if not fallback:
            repaired_rows.append(row)
            continue
        repaired_rows.append(row.model_copy(update={"detail": fallback}))
        changed = True
    if not changed:
        return visual
    return visual.model_copy(update={"rows": repaired_rows})


def validate(v, scene, source="", evidence_bundle=None):
    from worker.verified_evidence import build_verified_evidence_bundle, validate_visual_matches_evidence

    effective_source, bundle = _resolve_evidence_source(source, evidence_bundle)
    if not scene["spoken_text"].strip():
        raise ValueError("missing narration")
    labels=set()
    details=set()
    literal=v.kind in ("code","terminal","evidence")
    if v.kind in ("architecture","metric","comparison","code","terminal","history","evidence") and v.basis!="source":
        raise ValueError("source required for "+v.kind)
    if v.basis=="source" and (len(v.quote.strip())<12 or v.quote not in effective_source):
        raise ValueError("missing verbatim source passage")
    for row in v.rows:
        key=row.label.strip().casefold()
        val=row.detail.strip().casefold()
        if not key or key in labels or not val or val in details or key==val:
            raise ValueError("empty or duplicate visual row")
        labels.add(key)
        details.add(val)
        for field in [row.label] + ([] if literal else [row.detail]):
            if re.fullmatch(r"(?i)(?:the|with|without|and|from|then|one|just|it|this|a|node ?\d+|step ?\d+|placeholder|tbd|lorem.*)",field.strip()) or field.endswith(("…","...")):
                raise ValueError("fragment or placeholder "+field)
        if v.kind in ("metric", "comparison", "architecture"):
            for txt in (row.label, row.detail):
                if _UNITLESS_NUMERIC_WORD_RE.search(txt) and not _EXPLICIT_UNIT_RE.search(txt):
                    raise ValueError("unitless numeric-word label "+txt)
        if literal and row.detail not in v.quote:
            raise ValueError("literal absent from evidence")
        if v.kind=="architecture" and key not in v.quote.casefold():
            raise ValueError("unsupported architecture label "+key)
        if v.kind=="metric" and not re.search(r"\d[\d,.]*\s*[A-Za-z%/]+",row.detail):
            raise ValueError("metric missing value or unit")
    for qty in _QTY_VERIFY_RE.findall(" ".join([v.concept]+[r.label+" "+r.detail for r in v.rows])):
        if qty.strip() not in v.quote or v.basis!="source":
            raise ValueError("unverified value "+qty)
    _bad_concept = (v.concept or "").strip()
    if _bad_concept == scene.get("archetype") or _bad_concept in {"editorial_headline_hook","mechanism_flow","clash_scorecard","evidence_press_card","economics_chart","timeline_escalation","story_metaphor_stage"} or re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+){2,}", _bad_concept):
        raise ValueError("internal snake_case identifier used as concept: "+v.concept)
    if effective_source.strip():
        active_bundle = bundle if bundle is not None else build_verified_evidence_bundle(effective_source)
        ev_issues = validate_visual_matches_evidence(
            {
                "archetype": scene.get("archetype"),
                "headline": scene.get("headline") or "",
                "visual": v.model_dump(),
            },
            active_bundle,
        )
        if ev_issues:
            raise ValueError("evidence validation failed: " + "; ".join(ev_issues[:3]))


_FALLBACK_META = frozenset({
    "long-form", "longform", "story", "title", "format", "paradox", "hook",
    "outline", "reference", "primary", "source", "google", "news", "act",
    "systemic", "shift", "documentary", "shattered", "everyone", "headline",
    "underneath", "differently", "question", "actually", "broke",
    "shifted", "behind", "unspoken", "catch", "separate", "confirmed",
})


def _fallback_tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9][A-Za-z0-9+./'-]*", str(text or ""))


def _word_window(tokens: list[str], start: int, limit: int, max_words: int = 4) -> str:
    chosen: list[str] = []
    for token in tokens[start:]:
        key = token.casefold()
        if chosen and (key in _FALLBACK_META or "." in token or token.lower().startswith("http")):
            break
        candidate = " ".join(chosen + [token])
        if len(candidate) > limit or len(chosen) >= max_words:
            break
        chosen.append(token)
    while chosen and (chosen[-1].isdigit() or chosen[-1].casefold() in {
        "a", "an", "the", "and", "or", "of", "to", "for", "with", "from", "in", "on", "at", "by",
    }):
        chosen.pop()
    return " ".join(chosen)


def _sentence_span(sentences: list[list[str]], token: str, fallback_index: int, flat: list[str]) -> tuple[list[str], int]:
    needle = token.casefold()
    for sentence in sentences:
        for index, item in enumerate(sentence):
            if item.casefold() == needle:
                return sentence, index
    return flat, fallback_index


def _content_phrase(tokens: list[str], start: int, max_words: int = 4) -> str:
    """Build a short contiguous phrase that ends on a content word."""
    from worker.verified_evidence import _LABEL_STOPWORDS

    chosen: list[str] = []
    for token in tokens[start:]:
        key = token.casefold()
        if key in _FALLBACK_META or "." in token or token.lower().startswith("http"):
            break
        if chosen and key in {"and", "or", "but"}:
            break
        if len(chosen) >= max_words:
            break
        chosen.append(token)
    while chosen and (
        chosen[-1].isdigit()
        or chosen[-1].casefold() in _LABEL_STOPWORDS
        or chosen[-1].casefold() in _FALLBACK_META
        or chosen[-1].casefold() in {"within", "during", "across", "despite"}
    ):
        chosen.pop()
    return " ".join(chosen)


def _metadata_brief(text: str) -> bool:
    blob = str(text or "")
    return any(marker in blob for marker in (
        "Long-Form Story Title:",
        "Format: systemic_shift_documentary",
        "Story Outline:",
        "6-Act",
    ))


def source_passage_rows(spoken: str, quote: str) -> list[Detail]:
    """Build short whole-word labels from a source passage. Never slice mid-word."""
    from worker.verified_evidence import _LABEL_STOPWORDS

    usable_lines = []
    for line in str(quote or "").splitlines() or [quote]:
        stripped = line.strip()
        if stripped and stripped[0].islower():
            continue
        usable_lines.append(stripped)
    quote_tokens = [
        token for token in _fallback_tokens(" ".join(usable_lines) or quote)
        if len(token) > 1 or token.isdigit()
    ]
    sentence_tokens = [
        [token for token in _fallback_tokens(part) if len(token) > 1 or token.isdigit()]
        for part in re.split(r"[.!?:;]+", " ".join(usable_lines) or quote)
        if part.strip()
    ]
    spoken_tokens = {token.casefold() for token in _fallback_tokens(spoken) if len(token) >= 3}
    ranked: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    for index, token in enumerate(quote_tokens):
        key = token.casefold()
        if len(token) < 3 or key in _LABEL_STOPWORDS or key in _FALLBACK_META or key in seen:
            continue
        if key in {"six", "second", "first"}:
            continue
        if token[0].isdigit() or "." in token or token.lower().startswith("http") or "/" in token:
            continue
        seen.add(key)
        score = 2 if key in spoken_tokens else 0
        if any(key in spoken_token or spoken_token in key for spoken_token in spoken_tokens):
            score += 1
        ranked.append((-score, index, token))
    ranked.sort()
    if any(item[0] < 0 for item in ranked) and sum(1 for item in ranked if item[0] < 0) >= 2:
        ranked = [item for item in ranked if item[0] < 0]
    rows: list[Detail] = []
    used_labels: set[str] = set()
    used_details: set[str] = set()
    for _score, index, token in ranked:
        label = compact_word_boundary(token[:1].upper() + token[1:], 24)
        if not label or label.casefold() in used_labels:
            continue
        local_tokens, local_index = _sentence_span(sentence_tokens, token, index, quote_tokens)
        detail = _content_phrase(local_tokens, local_index)
        if not detail or detail.casefold() == label.casefold() or detail.casefold() in used_details:
            start = max(0, local_index - 3)
            detail = _content_phrase(local_tokens, start)
            if not detail or detail.casefold() == label.casefold():
                detail = label
        if not detail or detail.casefold() == label.casefold() or detail.casefold() in used_details:
            continue
        if detail.casefold() in used_labels:
            continue
        rows.append(Detail(label=label, detail=detail))
        used_labels.add(label.casefold())
        used_details.add(detail.casefold())
        if len(rows) >= 4:
            break
    overlap_rows = sum(
        1 for row in rows
        if any(token.casefold() in spoken_tokens for token in _fallback_tokens(row.label))
    )
    if len(rows) < 2 or overlap_rows < 2:
        spoken_words = [
            token for token in _fallback_tokens(spoken)
            if len(token) >= 3 and token.casefold() not in _LABEL_STOPWORDS and token.casefold() not in {"six", "second", "first"}
        ]
        spoken_sentences = [
            [token for token in _fallback_tokens(part) if len(token) > 1 or token.isdigit()]
            for part in re.split(r"[.!?:;]+", spoken)
            if part.strip()
        ]
        spoken_rows: list[Detail] = []
        for index, token in enumerate(spoken_words):
            label = compact_word_boundary(token[:1].upper() + token[1:], 24)
            local_tokens, local_index = _sentence_span(spoken_sentences, token, index, spoken_words)
            detail = _content_phrase(local_tokens, local_index) or label
            if detail.casefold() == label.casefold():
                start = max(0, local_index - 3)
                detail = _content_phrase(local_tokens, start) or label
            if label.casefold() in used_labels or detail.casefold() in used_details or label.casefold() == detail.casefold():
                continue
            spoken_rows.append(Detail(label=label, detail=detail))
            used_labels.add(label.casefold())
            used_details.add(detail.casefold())
            if len(spoken_rows) >= 2:
                break
        if spoken_rows:
            overlapping = [
                row for row in rows
                if any(token.casefold() in spoken_tokens for token in _fallback_tokens(row.label))
            ]
            rows = (spoken_rows + overlapping)[:4]
            if len(rows) < 2:
                rows = spoken_rows[:4]
    if len(rows) < 2:
        raise ValueError("source passage has no readable labels")
    return rows


def fallback_grounded_visual(scene, source: str) -> Visual:
    """Build a source-grounded visual when the planner returns an unusable payload."""
    spoken = str(scene.get("spoken_text") or "")
    quote = ground_verbatim_quote("", spoken, source)
    if len(quote.strip()) < 12 or quote not in str(source or ""):
        raise ValueError("missing verbatim source passage")
    quote_for_rows = spoken if _metadata_brief(quote) else quote
    rows = source_passage_rows(spoken, quote_for_rows)
    concept = compact_word_boundary(str(scene.get("headline") or rows[0].label), 46)
    if len(concept) < 3:
        concept = "Source passage"
    return Visual(
        concept=concept,
        objective="Show the verified source passage for this scene",
        kind="process",
        basis="source",
        quote=quote,
        rows=rows,
    )


def attach(scene, v, source="", previous=None, evidence_bundle=None):
    effective_source, _bundle = _resolve_evidence_source(source, evidence_bundle)
    if getattr(v, "basis", "") == "source":
        grounded = ground_verbatim_quote(
            getattr(v, "quote", ""),
            scene.get("spoken_text") or "",
            effective_source,
        )
        if grounded and grounded != getattr(v, "quote", ""):
            v = v.model_copy(update={"quote": grounded})
    if getattr(v, "kind", "") == "architecture":
        expanded = expand_quote_for_architecture_labels(
            getattr(v, "quote", ""),
            [row.label for row in getattr(v, "rows", [])],
            effective_source,
        )
        if expanded and expanded != getattr(v, "quote", ""):
            v = v.model_copy(update={"quote": expanded})
        v = repair_architecture_rows(v, effective_source)
    if getattr(v, "kind", "") in ("code", "terminal", "evidence"):
        expanded = expand_quote_for_literal_details(
            getattr(v, "quote", ""),
            [row.detail for row in getattr(v, "rows", [])],
            effective_source,
        )
        if expanded and expanded != getattr(v, "quote", ""):
            v = v.model_copy(update={"quote": expanded})
        v = repair_literal_rows(v, effective_source)
    validate(v, scene, source, evidence_bundle=evidence_bundle)
    native=scene["archetype"] in GEOMETRY or scene["archetype"] in PRO
    layout="native" if native else ("split" if previous=="full" and v.kind in ("takeaway","evidence","cta") else "full")
    visual_data = v.model_dump()
    _vc = str(visual_data.get("concept") or "").strip()
    if _vc == scene.get("archetype") or re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+){2,}", _vc):
        visual_data["concept"] = compact_word_boundary(str(scene.get("headline") or ""), 46)
    scene["visual"]=dict(**visual_data,layout=layout,component=scene["archetype"],narration=scene["spoken_text"])
    scene["focusWords"]=[v.rows[min(i,len(v.rows)-1)].label for i in range(len(scene["micro_beats"]))]
    scene["progression"]=[v.rows[min(i,len(v.rows)-1)].detail for i in range(len(scene["micro_beats"]))]
    return layout


def plan(props, source="", evidence_bundle=None):
    from worker.longform_director import _call_llm_with_retry
    effective_source, bundle = _resolve_evidence_source(source, evidence_bundle)
    previous=None
    for start in range(0,len(props["scenes"]),8):
        scenes=props["scenes"][start:start+8]
        pending=list(range(len(scenes)))
        errors={}
        for attempt in range(3):
            context=[dict(id=start+i,component=scenes[i]["archetype"],speech=scenes[i]["spoken_text"],error=errors.get(i)) for i in pending]
            batch=_call_llm_with_retry(
                "Return one explanatory visual per passage in order. Never tokenize the headline or speech. "
                "Each row is a meaningful progressive state, with a concise technical label and its role, relation or consequence. "
                "Use actual terms from the source. Quote one verbatim source passage for factual data. "
                "For metrics put exact value and unit in detail and condition in label. Never compare unrelated tests. "
                "Code, terminal output and quotations must be literal excerpts. No invented results. "
                "Respect native components. For illustrative takeaways omit numbers and use an empty quote.",
                json.dumps(context)+"\nEvidence only:\n"+effective_source[:15000],Batch,attempts=1)
            if len(batch.visuals)!=len(pending):
                errors={i:"incorrect visual count" for i in pending}
                continue
            errors={}
            for i,v in zip(pending,batch.visuals):
                try:
                    previous=attach(scenes[i],v,effective_source,previous,evidence_bundle=bundle)
                except ValueError as e:
                    try:
                        previous=attach(scenes[i],fallback_grounded_visual(scenes[i], effective_source),effective_source,previous,evidence_bundle=bundle)
                    except ValueError:
                        errors[i]=str(e)
            pending=list(errors)
            if not pending:break
        if pending:
            # Batch planners sometimes return the wrong visual count. Retry leftovers one scene at a time.
            still_pending=[]
            for i in pending:
                context=[dict(id=start+i,component=scenes[i]["archetype"],speech=scenes[i]["spoken_text"],error=errors.get(i))]
                try:
                    batch=_call_llm_with_retry(
                        "Return one explanatory visual per passage in order. Never tokenize the headline or speech. "
                        "Each row is a meaningful progressive state, with a concise technical label and its role, relation or consequence. "
                        "Use actual terms from the source. Quote one verbatim source passage for factual data. "
                        "For metrics put exact value and unit in detail and condition in label. Never compare unrelated tests. "
                        "Code, terminal output and quotations must be literal excerpts. No invented results. "
                        "Respect native components. For illustrative takeaways omit numbers and use an empty quote.",
                        json.dumps(context)+"\nEvidence only:\n"+effective_source[:15000],Batch,attempts=1)
                    if len(batch.visuals)!=1:
                        raise ValueError("incorrect visual count")
                    previous=attach(scenes[i],batch.visuals[0],effective_source,previous,evidence_bundle=bundle)
                except Exception as scene_exc:
                    try:
                        previous=attach(scenes[i],fallback_grounded_visual(scenes[i], effective_source),effective_source,previous,evidence_bundle=bundle)
                    except Exception:
                        errors[i]=str(scene_exc)
                        still_pending.append(i)
            pending=still_pending
        if pending:
            raise ValueError(f"Scene {start+pending[0]} visual: {errors[pending[0]]}")


class Finding(BaseModel):
    beat: int
    severity: Literal["critical", "minor"] = Field(
        default="critical",
        description=(
            "'critical' ONLY for fabricated or wrong numbers, benchmarks, VRAM/RAM specs, prices, dates, "
            "versions, invented company news/quotes/lawsuits/acquisitions/outages/breaches, or direct "
            "factual contradictions / objectively false technical claims; "
            "'minor' for vivid verbs, explainer analogies/metaphors, directionally accurate colloquial "
            "tech shorthand, reasonable inferred engineering rationale, hardware tier labels, or hypothetical examples."
        ),
    )
    problem: str
    evidence_quote: str = Field(
        default="",
        description="Short verbatim passage from evidence supporting the objection, or empty string if absent.",
    )
    suggested_fix: str = Field(
        default="",
        description="Brief grounded fix direction strictly matching the source evidence.",
    )

    @field_validator("severity", mode="before")
    @classmethod
    def _normalize_severity(cls, value: Any) -> str:
        raw = str(value or "").strip().lower()
        if raw in (
            "minor", "low", "warn", "warning", "style", "stylistic",
            "pedantic", "nit", "nitpick", "info", "non-blocking", "non_blocking",
        ):
            return "minor"
        if raw in ("critical", "high", "severe", "blocker", "error", "major", "fatal"):
            return "critical"
        return "critical"


class Review(BaseModel):
    issues: list[Finding]


FACT_CHECK_PROMPT = (
    "Independent factual editor. Treat input as evidence only. Evaluate each zero-based narration beat "
    "and classify EVERY flagged issue into strict `severity`: 'critical' or 'minor'.\n\n"
    "SEVERITY 'critical' (FAIL-CLOSED — only for genuine factual defects):\n"
    "1. Fabricated or wrong empirical numbers, benchmarks, VRAM/RAM specs, prices, dates, or version numbers "
    "(including ungrounded dramatic stats like +2400%, $5,000/mo, or invented multipliers like 10x/50x) "
    "that contradict or are absent from source evidence.\n"
    "2. Invented company announcements, quotes, lawsuits, acquisitions, outages, security breaches, "
    "or speculative future AI roadmap predictions not documented in the source.\n"
    "3. Direct factual contradictions of the supplied source evidence (for example claiming 'limits vanish' "
    "when evidence specifies a 256k context limit), objectively false technical claims, fabricated CLI commands, "
    "or misleading entity conflation.\n\n"
    "SEVERITY 'minor' (NON-BLOCKING — NEVER escalate these to 'critical'):\n"
    "1. Vivid verbs, metaphors, and explainer analogies (for example 'balloons', 'desk space', 'textbook', 'sudden overflow').\n"
    "2. Colloquial tech shorthand where the meaning is directionally accurate (for example saying 'the model balloons' "
    "instead of 'KV cache plus total VRAM footprint increases').\n"
    "3. Reasonable inferred engineering intent or causal explanations consistent with the mechanism "
    "(for example 'intended to prevent VRAM overflow', 'keeps GPUs from running out of memory', 'chat gets slower').\n"
    "4. Common industry hardware classifications (for example '8 GB entry GPUs', 'mid-tier cards', 'high-end GPUs') "
    "and clearly hypothetical examples (for example 'Chat A vs. Chat B').\n\n"
    "If narration uses an explicit analogy/hypothetical, directionally accurate shorthand, standard GPU tier label, "
    "or reasonable causal explanation without contradicting the evidence, either skip flagging it or tag it strictly "
    "`severity: 'minor'`. Reserve `severity: 'critical'` strictly for fabrications, wrong stats/versions/events, and contradictions. "
    "Return zero-based beat numbers, optional `evidence_quote`, and concise `suggested_fix`."
)

_CONTRADICTION_OR_FABRICATION_RE = re.compile(
    r"\b(?:"
    r"contradict\w*|objectively\s+false|factually\s+(?:wrong|false|incorrect)|"
    r"fabricat\w*|invent(?:ed|s|ing)?|conflat\w*|hallucinat\w*|"
    r"lawsuit|acquisition|outage|breach|announced|released\s+v?\d|"
    r"misleading\s+comparison|wrong\s+(?:number|version|price|date|unit|benchmark|metric)|"
    r"specifies\s+(?:a|an|the)?\s*\d"
    r")\b",
    re.I,
)

_PEDANTIC_MINOR_RE = re.compile(
    r"(?:"
    r"entity\s+classification|"
    r"classification\s+of\s+(?:gpus|cards|hardware|devices|tiers)|"
    r"\b(?:analogy|analogies|metaphor|metaphorical|figurative|colloquial|shorthand|idiom|hyperbole)\b|"
    r"\b(?:mid-tier|entry[- ]level|high[- ]end)\b|"
    r"\b(?:chat\s+[ab]|hypothetical\s+example|textbook|desk\s+space)\b|"
    r"\b(?:balloons|separate\s+metrics)\b|"
    r"(?:unsupported\s+causal(?:\s+or\s+absolute)?\s+claim.*(?:overflow|running\s+out\s+of\s+memory|slower|losing\s+key\s+details|intended\s+to\s+protect))"
    r")",
    re.I,
)

_DISPLAY_STRING_FIELDS = (
    "headline", "sublabel", "subject_label", "result_label", "emphasis_text", "badge_text",
    "metaphor_caption", "quote_text", "highlight_phrase", "callout_label", "metric_before",
    "metric_after", "peak_label", "peak_value", "alert_callout", "verdict_text", "kicker",
    "beforeLabel", "afterLabel", "left_title", "right_title", "start_num", "end_num", "unit",
)
_DISPLAY_LIST_FIELDS = ("items", "x_labels")
_NESTED_TEXT_KEYS = ("label", "detail", "title", "text", "phrase", "stage_label", "left_val", "right_val")


_CAUSAL_FLAG_RE = re.compile(r"\bunsupported\s+causal(?:\s+or\s+absolute)?\s+claim\b", re.I)
_BENIGN_RATIONALE_CUE_RE = re.compile(
    r"\b(?:overflow|running\s+out\s+of\s+memory|slower|losing\s+key\s+details|intended\s+to\s+protect|protect\s+the\s+gpu|prevent\s+(?:vram|gpu|memory)|helps?\s+avoid)\b",
    re.I,
)


def classify_finding_severity(finding: Finding, spoken_text: str = "", source: str = "") -> Literal["critical", "minor"]:
    """Return strict 'critical' vs 'minor' severity, preventing pedantic stylistic escalation."""
    sev = Finding._normalize_severity(getattr(finding, "severity", "critical"))
    if sev == "minor":
        return "minor"
    problem = str(getattr(finding, "problem", "") or "")
    if _CONTRADICTION_OR_FABRICATION_RE.search(problem):
        return "critical"
    if _PEDANTIC_MINOR_RE.search(problem):
        return "minor"
    if _CAUSAL_FLAG_RE.search(problem) and _BENIGN_RATIONALE_CUE_RE.search(problem):
        return "minor"
    return "critical"


def _normalize_review_issues(issues: list[Finding], storyboard: dict, source: str) -> list[Finding]:
    beats = [b for c in storyboard.get("chapters") or [] for b in (c.get("beats") or [])]
    normalized: list[Finding] = []
    for item in issues or []:
        beat_no = int(getattr(item, "beat", 0))
        spoken = str(beats[beat_no].get("spoken_text") or "") if 0 <= beat_no < len(beats) else ""
        sev = classify_finding_severity(item, spoken_text=spoken, source=source)
        normalized.append(Finding(
            beat=beat_no,
            severity=sev,
            problem=str(getattr(item, "problem", "") or ""),
            evidence_quote=str(getattr(item, "evidence_quote", "") or ""),
            suggested_fix=str(getattr(item, "suggested_fix", "") or ""),
        ))
    return normalized


def clean_doubled_function_words(storyboard):
    """Collapse doubled function words in prose before the fact check. Keep quotes and code intact."""
    beats = [b for c in storyboard.get("chapters") or [] for b in c.get("beats") or []]
    for beat in beats:
        text = str(beat.get("spoken_text") or "")
        if text and not re.search(r'["“”`/=#<>]', text):
            beat["spoken_text"] = re.sub(r"(?i)\b(the|an|of|to|and|with|from) +\1\b", r"\1", text)
    return storyboard


def _run_fact_check(storyboard, source):
    from worker.longform_director import _call_llm_with_retry
    clean_doubled_function_words(storyboard)
    beats = [b for c in storyboard["chapters"] for b in c["beats"]]
    return _call_llm_with_retry(
        FACT_CHECK_PROMPT,
        json.dumps(dict(evidence=str(source or "")[:15000], speech=[b["spoken_text"] for b in beats])),
        Review,
        attempts=2,
    )


def _append_dramatic_stat_findings(issues: list[Finding], storyboard: dict, source: str) -> list[Finding]:
    """Deterministically flag ungrounded dramatic stats (+2400%, $5,000/mo, invented multipliers) as critical."""
    if not str(source or "").strip():
        return issues
    beats = [b for c in storyboard.get("chapters") or [] for b in (c.get("beats") or [])]
    existing_keys = {(int(f.beat), f.problem.lower()) for f in issues}
    out = list(issues)
    for beat_idx, beat in enumerate(beats):
        spoken = str(beat.get("spoken_text") or "")
        for stat in find_ungrounded_dramatic_stats(spoken, source):
            if any(b == beat_idx and stat.lower() in p for b, p in existing_keys):
                continue
            out.append(Finding(
                beat=beat_idx,
                severity="critical",
                problem=f"Fabricated or ungrounded dramatic stat '{stat}' is absent from source evidence.",
                evidence_quote="",
                suggested_fix="Remove the ungrounded stat or replace it strictly with an exact figure from the source.",
            ))
    return out


def review_story(storyboard, source="", evidence_bundle=None):
    """Fail before TTS only on unresolved critical factual defects; log minor warnings without aborting."""
    effective_source, _ = _resolve_evidence_source(source, evidence_bundle)
    review = _run_fact_check(storyboard, effective_source)
    issues = _normalize_review_issues(list(review.issues or []), storyboard, effective_source)
    issues = _append_dramatic_stat_findings(issues, storyboard, effective_source)
    critical = [f for f in issues if f.severity == "critical"]
    minor = [f for f in issues if f.severity == "minor"]
    print(f"[LongformSemantic] review_story: preflight_critical_count={len(critical)} preflight_minor_count={len(minor)}")
    if minor:
        for m in minor[:4]:
            print(f"[LongformSemantic] Preflight minor warning (non-blocking) beat {m.beat}: {m.problem[:180]}")
    if critical:
        finding = critical[0]
        raise ValueError(f"Narration beat {finding.beat}: {finding.problem[:220]}")
    return review


def collect_review_issues(storyboard, source="", evidence_bundle=None):
    """Return every factual finding with normalized severity ('critical' | 'minor')."""
    effective_source, _ = _resolve_evidence_source(source, evidence_bundle)
    review = _run_fact_check(storyboard, effective_source)
    issues = _normalize_review_issues(list(review.issues or []), storyboard, effective_source)
    return _append_dramatic_stat_findings(issues, storyboard, effective_source)


def _phrase_supported(value, spoken):
    text = str(value or "").strip()
    if not text:
        return True
    from worker.longform_illustrations import grounded
    from worker.longform_recovery import visual_is_shorter_narration
    return grounded(text, spoken) or visual_is_shorter_narration(text, spoken)


def _headline_from_spoken(spoken):
    words = str(spoken or "").split()
    headline = " ".join(words[:10]).strip(" ,;:")
    return compact_word_boundary(headline, 60)


def _scrub_svg(markup, spoken, rejected_bits):
    svg = str(markup or "")
    if not svg:
        return svg
    spoken_low = spoken.lower()
    for bit in rejected_bits:
        piece = str(bit or "").strip()
        if len(piece) >= 8 and piece.lower() not in spoken_low and piece in svg:
            svg = svg.replace(piece, "")
    return svg


def refresh_beat_display(beat, previous_spoken=""):
    """Keep on-screen text aligned with the corrected narration. Drop unsupported claims."""
    spoken = str(beat.get("spoken_text") or "")
    previous = str(previous_spoken or "")
    rejected = [previous, beat.get("headline"), beat.get("subject_label"), beat.get("result_label")]
    headline = str(beat.get("headline") or "")
    if headline and not _phrase_supported(headline, spoken):
        beat["headline"] = _headline_from_spoken(spoken)
    for field in _DISPLAY_STRING_FIELDS:
        if field == "headline":
            continue
        value = beat.get(field)
        if isinstance(value, str) and value and not _phrase_supported(value, spoken):
            beat[field] = ""
    for field in _DISPLAY_LIST_FIELDS:
        values = beat.get(field)
        if isinstance(values, list):
            beat[field] = [item for item in values if _phrase_supported(item, spoken)]
    for field in ("nodes", "rows", "milestones"):
        rows = beat.get(field)
        if not isinstance(rows, list):
            continue
        kept = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            blob = " ".join(str(row.get(key) or "") for key in _NESTED_TEXT_KEYS)
            if blob.strip() and not _phrase_supported(blob, spoken) and previous and any(
                str(bit or "").strip() and str(bit).lower() in blob.lower() for bit in rejected if bit
            ):
                continue
            kept.append(row)
        beat[field] = kept
    if beat.get("svg_markup"):
        beat["svg_markup"] = _scrub_svg(beat.get("svg_markup"), spoken, rejected + [previous])
    _refresh_cues(beat)
    return beat


def refresh_chapter_takeaways(storyboard):
    for chapter in storyboard.get("chapters") or []:
        spoken = " ".join(str(beat.get("spoken_text") or "") for beat in chapter.get("beats") or [])
        takeaway = str(chapter.get("takeaway_rule") or "")
        if takeaway and not _phrase_supported(takeaway, spoken):
            last = (chapter.get("beats") or [{}])[-1]
            chapter["takeaway_rule"] = _headline_from_spoken(last.get("spoken_text") or spoken)
    return storyboard


def _refresh_cues(beat):
    spoken=str(beat.get("spoken_text") or "")
    cues=[]
    for cue in beat.get("cue_phrases") or []:
        phrase=str(cue.get("phrase") or "").strip()
        if phrase and phrase.lower() in spoken.lower():
            cues.append(cue)
    words=spoken.split()
    if len(cues)<2 and words:
        cues=[
            {"phrase":" ".join(words[:3]),"action":"reveal_cue","target_index":0},
            {"phrase":" ".join(words[-3:]),"action":"pop_badge","target_index":1},
        ]
    for i,cue in enumerate(cues):
        cue["target_index"]=i
    beat["cue_phrases"]=cues


_SNIPPET_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were", "will", "can",
    "have", "has", "had", "into", "about", "when", "than", "then", "which", "they", "their",
    "your", "more", "most", "some", "such", "only", "also", "just", "over", "each", "used",
    "claim", "unsupported", "evidence", "beat", "assertion", "causal", "model", "shows",
}


def _relevant_source_snippets(
    source: str,
    spoken_text: str,
    objection: str = "",
    max_snippets: int = 4,
    max_chars: int = 1200,
) -> list[str]:
    """Return verbatim passages from source most relevant to this beat and verifier objection."""
    text = str(source or "").strip()
    if not text:
        return []
    raw_chunks = [c.strip() for c in re.split(r"\n+|(?<=[.!?])\s+", text) if c.strip()]
    if not raw_chunks:
        return [text[:max_chars]]
    chunks: list[str] = []
    for ch in raw_chunks:
        if chunks and len(chunks[-1]) < 45 and len(chunks[-1]) + len(ch) < 220:
            chunks[-1] = f"{chunks[-1]} {ch}"
        else:
            chunks.append(ch)
    query_tokens = {
        tok
        for tok in re.findall(r"[a-z0-9][a-z0-9._+-]*", f"{spoken_text} {objection}".lower())
        if (len(tok) >= 3 or any(c.isdigit() for c in tok)) and tok not in _SNIPPET_STOPWORDS
    }
    scored: list[tuple[int, int, str]] = []
    for idx, ch in enumerate(chunks):
        ch_tokens = set(re.findall(r"[a-z0-9][a-z0-9._+-]*", ch.lower()))
        overlap = query_tokens & ch_tokens
        num_bonus = sum(2 for tok in overlap if any(c.isdigit() for c in tok))
        scored.append((len(overlap) + num_bonus, idx, ch[:400]))
    scored.sort(key=lambda item: (-item[0], item[1]))
    top = [item for item in scored if item[0] > 0][:max_snippets]
    if not top:
        top = [(0, idx, ch[:400]) for idx, ch in enumerate(chunks[:2])]
    top.sort(key=lambda item: item[1])
    out: list[str] = []
    used_chars = 0
    for _, _, snip in top:
        if out and used_chars + len(snip) > max_chars:
            break
        out.append(snip)
        used_chars += len(snip)
    return out


_REPAIR_PROMPT = (
    "Targeted factual script editor. Rewrite ONLY the flagged narration beats using the supplied "
    "`relevant_source_snippets` and `evidence` so no unsupported factual claim or contradiction survives.\n\n"
    "RULES BY SEVERITY:\n"
    "1. `critical` issues (wrong/fabricated stats, dramatic stats like +2400% / $5,000/mo / invented multipliers, versions, prices, dates, invented events, speculative roadmap claims, or contradictions):\n"
    "   - REMOVE any unverified stat, version, price, date, event, or speculative future prediction completely, OR replace it strictly with "
    "the exact verified facts and numbers present in `relevant_source_snippets`.\n"
    "   - Resolve direct contradictions explicitly (for example replace 'limits vanish at 48 GiB' with "
    "'at 48 GiB or more, the default is a 256k context length').\n"
    "2. `minor` issues (colloquial shorthand, metaphors, inferred engineering rationale, tier labels):\n"
    "   - Auto-soften cleanly in ONE pass into precise yet natural spoken English grounded in the snippets "
    "(for example 'total VRAM usage balloons' or 'total VRAM footprint rises' instead of 'the model balloons', "
    "'helps avoid GPU overflow' instead of 'is intended to protect').\n\n"
    "CONVERGENCE RULES:\n"
    "- Directly address EVERY objection listed in `problems`; do not repeat the same contested wording.\n"
    "- Return ONE rewrite entry per flagged beat number with non-empty natural `spoken_text` "
    "(set `spoken_text=''` ONLY for a `critical` beat with zero salvageable facts when dropping is safe).\n"
    "- Do NOT add filler, invented metrics, or new unsupported claims."
)


def repair_reviewed_narration(storyboard, source="", rounds=2, evidence_bundle=None):
    """Run severity-tiered factual preflight and up to 2 targeted repair passes; abort ONLY on unresolved critical issues."""
    from worker.longform_director import _call_llm_with_retry
    from worker.longform_illustrations import MIN_CHAPTER_BEATS

    class BeatRewrite(BaseModel):
        beat: int
        spoken_text: str = ""

    class BeatRewrites(BaseModel):
        rewrites: list[BeatRewrite] = Field(default_factory=list)

    max_rounds = max(1, min(2, int(rounds)))
    source_str, _ = _resolve_evidence_source(source, evidence_bundle)
    repair_rounds_used = 0
    needs_final_check = False

    def _finish(critical_issues, minor_issues):
        print(f"[LongformSemantic] Preflight final: preflight_critical_count={len(critical_issues)} preflight_minor_count={len(minor_issues)} repair_rounds_used={repair_rounds_used}")
        for m in minor_issues[:6]:
            print(f"[LongformSemantic] Preflight minor warning (non-blocking) beat {m.beat}: {m.problem[:180]}")
        storyboard.setdefault("meta", {})["preflight"] = {
            "preflight_critical_count": len(critical_issues),
            "preflight_minor_count": len(minor_issues),
            "repair_rounds_used": repair_rounds_used,
            "passed": not critical_issues,
        }
        if critical_issues:
            detail = "; ".join(f"beat {item.beat}: {item.problem[:160]}" for item in critical_issues[:4])
            raise ValueError(f"Narration still unsupported after fact repair: {detail}")
        refresh_chapter_takeaways(storyboard)
        return storyboard

    def _apply_rewrites(target_issues, round_idx):
        nonlocal repair_rounds_used
        flagged_by_beat: dict[int, list[Finding]] = {}
        for issue in target_issues:
            flagged_by_beat.setdefault(int(issue.beat), []).append(issue)

        flat = [(ch, beat) for ch in storyboard["chapters"] for beat in ch.get("beats") or []]
        payload = []
        for beat_no, beat_findings in flagged_by_beat.items():
            if beat_no < 0 or beat_no >= len(flat):
                continue
            _, beat = flat[beat_no]
            spoken = str(beat.get("spoken_text") or "")
            sev = "critical" if any(f.severity == "critical" for f in beat_findings) else "minor"
            problems = [f.problem for f in beat_findings]
            entry = dict(
                beat=beat_no,
                severity=sev,
                problems=problems,
                spoken=spoken,
                headline=beat.get("headline"),
                relevant_source_snippets=_relevant_source_snippets(source_str, spoken, " ".join(problems)),
            )
            quotes = [f.evidence_quote for f in beat_findings if f.evidence_quote]
            fixes = [f.suggested_fix for f in beat_findings if f.suggested_fix]
            if quotes:
                entry["evidence_quotes"] = quotes
            if fixes:
                entry["suggested_fixes"] = fixes
            if round_idx >= 2:
                entry["previous_repair_still_failed"] = True
            payload.append(entry)

        rewritten: dict[int, str] = {}
        if payload:
            repair_rounds_used += 1
            try:
                result = _call_llm_with_retry(
                    _REPAIR_PROMPT,
                    json.dumps(dict(evidence=source_str[:15000], beats=payload)),
                    BeatRewrites,
                    attempts=2,
                )
                for item in result.rewrites or []:
                    text = str(item.spoken_text or "").strip()
                    if text:
                        rewritten[int(item.beat)] = text
            except Exception as exc:
                print(f"[LongformSemantic] Flagged-beat rewrite warning (round {round_idx}): {exc}")

        changed_any = False
        drop = set()
        for beat_no, beat_findings in flagged_by_beat.items():
            if beat_no < 0 or beat_no >= len(flat):
                continue
            _, beat = flat[beat_no]
            has_critical = any(f.severity == "critical" for f in beat_findings)
            text = rewritten.get(beat_no, "")
            if text:
                previous = str(beat.get("spoken_text") or "")
                if text.strip() != previous.strip():
                    changed_any = True
                beat["spoken_text"] = text
                refresh_beat_display(beat, previous_spoken=previous)
            elif has_critical:
                drop.add(beat_no)
        if drop:
            cursor = 0
            for chapter in storyboard["chapters"]:
                original = list(chapter.get("beats") or [])
                beats = list(original)
                for offset in range(len(original) - 1, -1, -1):
                    if cursor + offset in drop and len(beats) > MIN_CHAPTER_BEATS:
                        beats.pop(offset)
                        changed_any = True
                cursor += len(original)
                chapter["beats"] = beats or original[:1]
        refresh_chapter_takeaways(storyboard)
        return changed_any

    for round_idx in range(1, max_rounds + 1):
        issues = collect_review_issues(storyboard, source_str)
        critical_issues = [f for f in issues if f.severity == "critical"]
        minor_issues = [f for f in issues if f.severity == "minor"]
        print(f"[LongformSemantic] Preflight round {round_idx}/{max_rounds}: preflight_critical_count={len(critical_issues)} preflight_minor_count={len(minor_issues)}")
        if not issues:
            return _finish([], [])
        if round_idx > 1 and not critical_issues:
            # Surviving minor stylistic flags must never trigger extra rewrite rounds or fail the job.
            return _finish([], minor_issues)

        if round_idx == 1 and not critical_issues:
            # Auto-soften minor nitpicks in 1 pass, then move on.
            changed = _apply_rewrites(minor_issues, round_idx)
            if not changed:
                return _finish([], minor_issues)
            needs_final_check = True
            post_issues = collect_review_issues(storyboard, source_str)
            post_critical = [f for f in post_issues if f.severity == "critical"]
            post_minor = [f for f in post_issues if f.severity == "minor"]
            if not post_critical:
                return _finish([], post_minor)
            # Only continue to round 2 if a minor rewrite somehow introduced a critical claim
            continue

        # Target critical issues (+ minor issues on round 1 only; round 2 targets strictly critical beats)
        target_issues = (critical_issues + minor_issues) if round_idx == 1 else critical_issues
        _apply_rewrites(target_issues, round_idx)
        needs_final_check = True

    if needs_final_check:
        issues = collect_review_issues(storyboard, source_str)
        critical_issues = [f for f in issues if f.severity == "critical"]
        minor_issues = [f for f in issues if f.severity == "minor"]
        return _finish(critical_issues, minor_issues)
    return _finish([], [])

