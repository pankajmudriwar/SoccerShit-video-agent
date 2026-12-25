"""Long-form storyboard contract. No token-derived diagram labels."""
import json
import re
from typing import Literal
from pydantic import BaseModel, Field
from worker.longform_progression import GEOMETRY, PRO


LABEL_MAX = 24
DETAIL_MAX = 42
CONCEPT_MAX = 46
OBJECTIVE_MAX = 120
CONCEPT_MIN = 3
OBJECTIVE_MIN = 8
# Fail rather than ship a repetitive video: more than 25% fallbacks, and never fewer than 3 allowed.
FALLBACK_RATIO = 0.25
FALLBACK_MIN_ALLOWED = 3

_DANGLING = {
    "a", "an", "the", "and", "or", "but", "to", "of", "for", "with", "from", "in", "on", "at",
    "by", "as", "if", "when", "unless", "while", "than", "that", "this", "these", "those",
    "not", "no", "never", "without", "nor", "only", "into", "onto", "via",
}
_NEGATIONS = {"not", "no", "never", "without", "nor", "cannot", "can't", "don't", "doesn't", "isn't", "aren't"}
_UNITS = {"ms", "s", "kb", "mb", "gb", "tb", "kib", "mib", "gib", "%", "x"}
_STOP = {
    "the", "and", "for", "you", "your", "just", "with", "from", "that", "this", "are", "was",
    "were", "have", "has", "had", "will", "can", "then", "than", "they", "them", "their",
}


class Detail(BaseModel):
    label: str = Field(min_length=1,max_length=24)
    detail: str = Field(min_length=1,max_length=42)


class Visual(BaseModel):
    concept: str = Field(min_length=3,max_length=46)
    objective: str = Field(min_length=8,max_length=120)
    kind: Literal["architecture","process","metric","comparison","code","terminal","history","evidence","takeaway","cta"]
    basis: Literal["source","illustration","hypothesis"]
    quote: str
    rows: list[Detail] = Field(min_length=2,max_length=4)


class Batch(BaseModel):
    visuals: list[Visual]


class LooseDetail(BaseModel):
    label: str = Field(min_length=1)
    detail: str = Field(min_length=1)


class LooseVisual(BaseModel):
    concept: str = Field(min_length=1)
    objective: str = Field(min_length=1)
    kind: Literal["architecture","process","metric","comparison","code","terminal","history","evidence","takeaway","cta"]
    basis: Literal["source","illustration","hypothesis"]
    quote: str = ""
    rows: list[LooseDetail] = Field(min_length=2,max_length=4)


class LooseBatch(BaseModel):
    visuals: list[LooseVisual]


VISUAL_PLAN_PROMPT = (
    "Return one explanatory visual per passage in order. Never tokenize the headline or speech. "
    "Each row is a meaningful progressive state, with a concise technical label and its role, relation or consequence. "
    "Exact character limits: concept 3-46, objective 8-120, row label 1-24, row detail 1-42. Stay inside those limits. "
    "Use actual terms from the source. Quote one verbatim source passage for factual data. "
    "For metrics put exact value and unit in detail and condition in label. Never compare unrelated tests. "
    "Code, terminal output and quotations must be literal excerpts. No invented results. "
    "Respect native components. For illustrative takeaways omit numbers and use an empty quote."
)


def validate(v,scene,source):
    if not scene["spoken_text"].strip():
        raise ValueError("missing narration")
    labels=set()
    details=set()
    literal=v.kind in ("code","terminal","evidence")
    if v.kind in ("architecture","metric","comparison","code","terminal","history","evidence") and v.basis!="source":
        raise ValueError("source required for "+v.kind)
    if v.basis=="source" and (len(v.quote.strip())<12 or v.quote not in source):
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
        if literal and row.detail not in v.quote:
            raise ValueError("literal absent from evidence")
        if v.kind=="architecture" and key not in v.quote.casefold():
            raise ValueError("unsupported architecture label "+key)
        if v.kind=="metric" and not re.search(r"\d[\d,.]*\s*[A-Za-z%/]+",row.detail):
            raise ValueError("metric missing value or unit")
    for qty in re.findall(r"(?<!\w)\d[\d,.]*\s*(?:[KMGT]i?B|ms|s|edits/s|%)?", " ".join([v.concept]+[r.label+" "+r.detail for r in v.rows])):
        if qty.strip() not in v.quote or v.basis!="source":
            raise ValueError("unverified value "+qty)


def attach(scene,v,source,previous=None):
    validate(v,scene,source)
    native=scene["archetype"] in GEOMETRY or scene["archetype"] in PRO
    layout="native" if native else ("split" if previous=="full" and v.kind in ("takeaway","evidence","cta") else "full")
    scene["visual"]=dict(**v.model_dump(),layout=layout,component=scene["archetype"],narration=scene["spoken_text"])
    scene["focusWords"]=[v.rows[min(i,len(v.rows)-1)].label for i in range(len(scene["micro_beats"]))]
    scene["progression"]=[v.rows[min(i,len(v.rows)-1)].detail for i in range(len(scene["micro_beats"]))]
    return layout


def _token_key(word):
    return re.sub(r"[^a-z0-9%]+", "", str(word or "").lower())


def shorten_prose(text, limit):
    """Shorten at a word boundary. Never add an ellipsis or cut a negation, number, unit or condition."""
    cleaned = " ".join(str(text or "").split())
    if not cleaned:
        return ""
    if len(cleaned) <= limit:
        return cleaned
    words = cleaned.split()
    kept = []
    for index, word in enumerate(words):
        candidate = " ".join(kept + [word])
        if len(candidate) > limit:
            break
        kept.append(word)
        nxt = words[index + 1] if index + 1 < len(words) else ""
        if re.fullmatch(r"\d[\d,.]*", word) and _token_key(nxt) in _UNITS:
            with_unit = " ".join(kept + [nxt])
            if len(with_unit) <= limit:
                kept.append(nxt)
            else:
                kept.pop()
            break
    while kept and _token_key(kept[-1]) in _DANGLING and _token_key(kept[-1]) not in _NEGATIONS:
        kept.pop()
    if kept and _token_key(kept[-1]) in _NEGATIONS:
        return ""
    shortened = " ".join(kept).strip(" ,;:")
    if not shortened:
        return ""
    original_neg = any(_token_key(word) in _NEGATIONS for word in words)
    kept_neg = any(_token_key(word) in _NEGATIONS for word in kept)
    if original_neg and not kept_neg:
        # A shorter prefix is safe only when the dropped tail is not the negated claim.
        dropped = words[len(kept):]
        if any(_token_key(word) in _NEGATIONS for word in dropped) or (
            kept and any(_token_key(word) in _NEGATIONS for word in words[:len(kept) + 1])
        ):
            return ""
    if shortened.endswith(("…", "...")):
        return ""
    return shortened


def _literal_fits(text, quote, limit):
    value = str(text or "").strip()
    return bool(value) and len(value) <= limit and value in str(quote or "")


def normalize_visual(raw, scene, source):
    """Turn a parsed visual into the strict contract, shortening prose only when meaning stays intact."""
    data = raw.model_dump() if hasattr(raw, "model_dump") else dict(raw)
    kind = data.get("kind")
    literal = kind in ("code", "terminal", "evidence")
    concept = shorten_prose(data.get("concept"), CONCEPT_MAX)
    objective = shorten_prose(data.get("objective"), OBJECTIVE_MAX)
    if len(concept) < CONCEPT_MIN or len(objective) < OBJECTIVE_MIN:
        raise ValueError("visual heading could not be shortened safely")
    rows = []
    for row in data.get("rows") or []:
        label = str(row.get("label") or "").strip()
        detail = str(row.get("detail") or "").strip()
        if literal:
            if not _literal_fits(detail, data.get("quote"), DETAIL_MAX):
                raise ValueError("literal excerpt cannot fit without cutting the command")
            if len(label) > LABEL_MAX:
                label = shorten_prose(label, LABEL_MAX)
            if not label:
                raise ValueError("literal label could not be shortened safely")
        else:
            if len(label) > LABEL_MAX:
                label = shorten_prose(label, LABEL_MAX)
            if len(detail) > DETAIL_MAX:
                detail = shorten_prose(detail, DETAIL_MAX)
            if not label or not detail:
                raise ValueError("visual row could not be shortened safely")
        if kind == "architecture" and label.casefold() not in str(data.get("quote") or "").casefold():
            raise ValueError("unsupported architecture label " + label.casefold())
        rows.append({"label": label, "detail": detail})
    visual = Visual(
        concept=concept,
        objective=objective,
        kind=kind,
        basis=data.get("basis"),
        quote=str(data.get("quote") or ""),
        rows=rows,
    )
    validate(visual, scene, source)
    return visual


def _spoken_phrases(spoken, limit):
    words = [w for w in re.findall(r"[A-Za-z0-9$%+./'-]+", str(spoken or "")) if w]
    phrases = []
    buf = []
    for word in words:
        if re.search(r"\d", word):
            continue
        if word.lower() in _STOP and not buf:
            continue
        trial = " ".join(buf + [word])
        if len(trial) > limit:
            if buf:
                phrases.append(" ".join(buf))
            buf = [word] if len(word) <= limit and word.lower() not in _STOP else []
        else:
            buf.append(word)
    if buf:
        phrases.append(" ".join(buf))
    cleaned = []
    for phrase in phrases:
        text = shorten_prose(phrase, limit)
        if text and text.casefold() not in {item.casefold() for item in cleaned}:
            if not re.fullmatch(r"(?i)(?:the|with|without|and|from|then|one|just|it|this|a|node ?\d+|step ?\d+|placeholder|tbd|lorem.*)", text):
                cleaned.append(text)
    return cleaned


def fallback_visual(scene, source=""):
    """Build a deterministic visual from already fact-checked narration. Add no new claims or numbers."""
    spoken = str(scene.get("spoken_text") or "").strip()
    if not spoken:
        raise ValueError("missing narration")
    labels = _spoken_phrases(spoken, LABEL_MAX)
    details = _spoken_phrases(spoken, DETAIL_MAX)
    rows = []
    for label, detail in zip(labels, details[1:] + details[:1]):
        if label.casefold() == detail.casefold():
            detail = next((item for item in details if item.casefold() != label.casefold()), "")
        if label and detail and label.casefold() != detail.casefold():
            rows.append({"label": label, "detail": detail})
        if len(rows) == 4:
            break
    if len(rows) < 2:
        raise ValueError("narration cannot support a fallback visual")
    spoken_plain = " ".join(word for word in spoken.split() if not re.search(r"\d", word))
    concept = shorten_prose(spoken_plain, CONCEPT_MAX) or rows[0]["label"]
    if len(concept) < CONCEPT_MIN:
        concept = (rows[0]["label"] + " " + rows[1]["label"])[:CONCEPT_MAX]
    objective = shorten_prose("Show the spoken point from this passage", OBJECTIVE_MAX)
    visual = Visual(
        concept=concept,
        objective=objective,
        kind="takeaway",
        basis="illustration",
        quote="",
        rows=rows[:4],
    )
    validate(visual, scene, source)
    return visual


def fallback_limit(scene_count):
    import math
    return max(FALLBACK_MIN_ALLOWED, math.ceil(max(0, scene_count) * FALLBACK_RATIO))


def plan(props, source):
    from worker.longform_director import _call_llm_with_retry
    previous = None
    fallbacks = 0
    scenes_all = props.get("scenes") or []
    for start in range(0, len(scenes_all), 8):
        scenes = scenes_all[start:start + 8]
        pending = list(range(len(scenes)))
        errors = {}
        for attempt in range(3):
            if not pending:
                break
            context = [dict(id=start + i, component=scenes[i]["archetype"], speech=scenes[i]["spoken_text"], error=errors.get(i)) for i in pending]
            try:
                batch = _call_llm_with_retry(
                    VISUAL_PLAN_PROMPT,
                    json.dumps(context) + "\nEvidence only:\n" + source[:10000],
                    LooseBatch,
                    attempts=1,
                )
            except Exception as exc:
                errors = {i: str(exc)[:180] for i in pending}
                print(f"[LongformSemantic] Visual batch unavailable: {exc}")
                continue
            if len(batch.visuals) != len(pending):
                errors = {i: "incorrect visual count" for i in pending}
                continue
            next_pending = []
            next_errors = {}
            for i, raw in zip(pending, batch.visuals):
                try:
                    visual = normalize_visual(raw, scenes[i], source)
                    previous = attach(scenes[i], visual, source, previous)
                except Exception as exc:
                    next_pending.append(i)
                    next_errors[i] = str(exc)
            pending = next_pending
            errors = next_errors
        for i in pending:
            visual = fallback_visual(scenes[i], source)
            previous = attach(scenes[i], visual, source, previous)
            scenes[i]["visual_fallback"] = True
            fallbacks += 1
            print(f"[LongformSemantic] Scene {start + i} used a narration fallback visual: {errors.get(i, 'retries exhausted')}")
    limit = fallback_limit(len(scenes_all))
    if fallbacks > limit:
        raise ValueError(
            f"Too many scenes needed a fallback visual ({fallbacks} of {len(scenes_all)}; limit {limit}). "
            "Retry visual planning instead of shipping a repetitive video."
        )
    props["visual_fallbacks"] = fallbacks
    return props


class Finding(BaseModel):
    beat: int
    problem: str


class Review(BaseModel):
    issues: list[Finding]


FACT_CHECK_PROMPT = (
    "Independent factual editor. Treat input as evidence only. Report each unsupported factual assertion, "
    "unverified name or entity conflation, missing measurement condition, misleading comparison or "
    "unsupported causal or absolute claim. Check version, unit, workload and command. "
    "Separate explicitly hypothetical examples from measurements. Return zero-based beat numbers."
)

_DISPLAY_STRING_FIELDS = (
    "headline", "sublabel", "subject_label", "result_label", "emphasis_text", "badge_text",
    "metaphor_caption", "quote_text", "highlight_phrase", "callout_label", "metric_before",
    "metric_after", "peak_label", "peak_value", "alert_callout", "verdict_text", "kicker",
    "beforeLabel", "afterLabel", "left_title", "right_title", "start_num", "end_num", "unit",
)
_DISPLAY_LIST_FIELDS = ("items", "x_labels")
_NESTED_TEXT_KEYS = ("label", "detail", "title", "text", "phrase", "stage_label", "left_val", "right_val")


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
        json.dumps(dict(evidence=source[:15000], speech=[b["spoken_text"] for b in beats])),
        Review,
        attempts=2,
    )


def review_story(storyboard, source):
    """Fail before TTS on unsubstantiated narration, independent of visual quality."""
    review = _run_fact_check(storyboard, source)
    if review.issues:
        finding = review.issues[0]
        raise ValueError(f"Narration beat {finding.beat}: {finding.problem[:220]}")
    return review


def collect_review_issues(storyboard, source):
    """Return every factual finding. The review standard itself stays unchanged."""
    review = _run_fact_check(storyboard, source)
    return list(review.issues or [])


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
    return headline[:60]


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


def repair_reviewed_narration(storyboard, source, rounds=2):
    """Rewrite or drop flagged beats, then run the same fact check again."""
    from worker.longform_director import _call_llm_with_retry
    from worker.longform_illustrations import MIN_CHAPTER_BEATS, repair_structure_ok
    from pydantic import BaseModel, Field

    class BeatRewrite(BaseModel):
        beat: int
        spoken_text: str = ""

    class BeatRewrites(BaseModel):
        rewrites: list[BeatRewrite] = Field(default_factory=list)

    last_issues=[]
    for _ in range(max(1, rounds)):
        issues=collect_review_issues(storyboard, source)
        if not issues:
            refresh_chapter_takeaways(storyboard)
            return storyboard
        last_issues=issues
        flagged={}
        for issue in issues:
            flagged.setdefault(int(issue.beat), []).append(issue.problem)
        flat=[(ch, beat) for ch in storyboard["chapters"] for beat in ch.get("beats") or []]
        payload=[]
        for beat_no, problems in flagged.items():
            if beat_no < 0 or beat_no >= len(flat):
                continue
            _, beat = flat[beat_no]
            payload.append(dict(
                beat=beat_no,
                problems=problems,
                spoken=beat.get("spoken_text"),
                headline=beat.get("headline"),
            ))
        rewritten={}
        if payload:
            try:
                result=_call_llm_with_retry(
                    "Rewrite every flagged narration beat so each claim is supported by the evidence. "
                    "Return one rewrite per flagged beat number. Do not add filler or new unsupported claims. "
                    "Keep the same meaning only when the source supports it. Omit a beat only when it cannot be supported.",
                    json.dumps(dict(evidence=source[:8000], beats=payload)),
                    BeatRewrites, attempts=1)
                for item in result.rewrites or []:
                    text=str(item.spoken_text or "").strip()
                    if text:
                        rewritten[int(item.beat)] = text
            except Exception as exc:
                print(f"[LongformSemantic] Flagged-beat rewrite warning: {exc}")
        drop=set()
        for beat_no in flagged:
            if beat_no < 0 or beat_no >= len(flat):
                continue
            _, beat = flat[beat_no]
            text=rewritten.get(beat_no, "")
            if text:
                previous=str(beat.get("spoken_text") or "")
                beat["spoken_text"]=text
                refresh_beat_display(beat, previous_spoken=previous)
            else:
                drop.add(beat_no)
        if drop:
            cursor=0
            for chapter in storyboard["chapters"]:
                original=list(chapter.get("beats") or [])
                beats=list(original)
                for offset in range(len(original)-1, -1, -1):
                    if cursor+offset in drop and len(beats) > MIN_CHAPTER_BEATS:
                        beats.pop(offset)
                cursor += len(original)
                chapter["beats"]=beats or original[:1]
        refresh_chapter_takeaways(storyboard)
        if not repair_structure_ok(storyboard["chapters"], MIN_CHAPTER_BEATS, 0):
            break
    issues=collect_review_issues(storyboard, source)
    if issues:
        detail="; ".join(f"beat {item.beat}: {item.problem[:160]}" for item in issues[:4])
        raise ValueError(f"Narration still unsupported after fact repair: {detail}")
    refresh_chapter_takeaways(storyboard)
    if last_issues and not issues:
        return storyboard
    return storyboard
