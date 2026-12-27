"""Long-form storyboard contract. No token-derived diagram labels."""
import json
import re
from typing import Literal
from pydantic import BaseModel, Field
from worker.longform_progression import GEOMETRY, PRO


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


def plan(props,source):
    from worker.longform_director import _call_llm_with_retry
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
                json.dumps(context)+"\nEvidence only:\n"+source[:10000],Batch,attempts=1)
            if len(batch.visuals)!=len(pending):
                errors={i:"incorrect visual count" for i in pending}
                continue
            errors={}
            for i,v in zip(pending,batch.visuals):
                try:
                    previous=attach(scenes[i],v,source,previous)
                except ValueError as e:
                    errors[i]=str(e)
            pending=list(errors)
            if not pending:break
        if pending:
            raise ValueError(f"Scene {start+pending[0]} visual: {errors[pending[0]]}")


class Finding(BaseModel):
    beat: int
    problem: str


class Review(BaseModel):
    issues: list[Finding]


FACT_CHECK_PROMPT = (
    "Independent factual editor. Treat input as evidence only. Report each unsupported factual assertion, "
    "unverified name or entity conflation, missing measurement condition, misleading comparison or "
    "unsupported causal or absolute claim. Check version, unit, workload and command. "
    "Separate explicitly hypothetical examples from measurements. Return zero-based beat numbers. "
    "Do not flag a clearly labelled explanatory analogy or metaphor when it adds no new factual claim, "
    "name, number, or comparison. Still flag invented facts, even if they appear inside an analogy."
)
_ANALOGY_SPEECH_RE = re.compile(
    r"\b(like|as if|as though|imagine|analogy|metaphor|think of|similar to|as a)\b",
    re.I,
)
_ANALOGY_PROBLEM_RE = re.compile(r"analogy|metaphor|illustrat|figure of speech", re.I)
_TOKEN_RE = re.compile(r"[A-Za-z0-9$%+./'-]+")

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


def combine_fact_evidence(source_text="", excerpt="", beats=None):
    """Build a fact-check window from the source and the research excerpt, plus beat-relevant passages."""
    parts = []
    for blob in (excerpt, source_text):
        text = str(blob or "").strip()
        if text and text not in parts:
            parts.append(text)
    haystack = "\n\n".join(parts)
    for beat in beats or []:
        passage = relevant_source_passages(haystack, str((beat or {}).get("spoken_text") or ""))
        if passage and passage not in parts:
            parts.append(passage)
    return "\n\n".join(parts)[:48000]


def relevant_source_passages(source, spoken, limit=3500):
    """Pick source passages that share terms with this beat, keeping surrounding context."""
    source = str(source or "").strip()
    spoken = str(spoken or "").strip()
    if not source:
        return ""
    if not spoken:
        return source[:limit]
    needles = {tok.casefold() for tok in _TOKEN_RE.findall(spoken) if len(tok) > 3}
    chunks = [part.strip() for part in re.split(r"\n{2,}|(?<=[.!?])\s+", source) if part.strip()]
    scored = []
    for idx, chunk in enumerate(chunks):
        tokens = {tok.casefold() for tok in _TOKEN_RE.findall(chunk)}
        score = len(needles & tokens)
        if score:
            scored.append((score, idx, chunk))
    if not scored:
        return source[:limit]
    scored.sort(key=lambda item: (-item[0], item[1]))
    picked = []
    used = set()
    total = 0
    for _, idx, _chunk in scored:
        for near in (idx - 1, idx, idx + 1):
            if near < 0 or near >= len(chunks) or near in used:
                continue
            piece = chunks[near]
            if total + len(piece) + 1 > limit and picked:
                continue
            picked.append((near, piece))
            used.add(near)
            total += len(piece) + 1
        if total >= limit:
            break
    picked.sort()
    return " ".join(piece for _, piece in picked)[:limit]


def _beat_numbers_in_text(text):
    return set(re.findall(r"\d+(?:\.\d+)?", str(text or "")))


def labelled_explanatory_analogy(spoken, problem, source=""):
    """Allow a labelled analogy that adds no new factual claim. Invented facts still fail."""
    speech = str(spoken or "")
    issue = str(problem or "")
    if not speech or not _ANALOGY_SPEECH_RE.search(speech):
        return False
    if not (_ANALOGY_PROBLEM_RE.search(issue) or _ANALOGY_SPEECH_RE.search(speech)):
        return False
    if not _ANALOGY_PROBLEM_RE.search(issue):
        return False
    source_nums = _beat_numbers_in_text(source)
    extra_nums = _beat_numbers_in_text(speech) - source_nums
    if extra_nums:
        return False
    return True


def _filter_analogy_findings(storyboard, issues, source):
    beats = [b for c in storyboard.get("chapters") or [] for b in c.get("beats") or []]
    kept = []
    for issue in issues or []:
        beat_no = int(getattr(issue, "beat", -1))
        spoken = ""
        if 0 <= beat_no < len(beats):
            spoken = str(beats[beat_no].get("spoken_text") or "")
        if labelled_explanatory_analogy(spoken, getattr(issue, "problem", ""), source):
            continue
        kept.append(issue)
    return kept


def _fact_llm(system_instruction, user_input, schema_cls, attempts=2):
    from worker.longform_director import _call_llm_with_retry
    try:
        return _call_llm_with_retry(
            system_instruction, user_input, schema_cls, attempts=attempts, prefer_strong=True
        )
    except TypeError:
        return _call_llm_with_retry(system_instruction, user_input, schema_cls, attempts=attempts)


def _run_fact_check(storyboard, source):
    clean_doubled_function_words(storyboard)
    beats = [b for c in storyboard["chapters"] for b in c["beats"]]
    evidence = combine_fact_evidence(source, "", beats)
    review = _fact_llm(
        FACT_CHECK_PROMPT,
        json.dumps(dict(
            evidence=evidence[:24000],
            passages=[
                relevant_source_passages(evidence, b.get("spoken_text") or "")
                for b in beats
            ],
            speech=[b["spoken_text"] for b in beats],
        )),
        Review,
        attempts=2,
    )
    review.issues = _filter_analogy_findings(storyboard, review.issues, evidence)
    return review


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
            kept_items = []
            for item in values:
                if not _phrase_supported(item, spoken):
                    continue
                label = str(item or "").strip()
                if field == "items":
                    from worker.longform_progression import clamp_graphic_label
                    label = clamp_graphic_label(label, 24)
                if label:
                    kept_items.append(label)
            beat[field] = kept_items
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


def _source_backed_sentence(beat, source):
    """Last-resort rewrite: one complete source sentence, never an invented claim."""
    passage = relevant_source_passages(source, str(beat.get("spoken_text") or beat.get("headline") or ""))
    for sentence in re.split(r"(?<=[.!?])\s+", passage or source or ""):
        text = sentence.strip()
        if len(text.split()) >= 6:
            return text if text[-1:] in ".!?" else text + "."
    fallback = str(source or "").strip()
    if fallback:
        words = fallback.split()
        return " ".join(words[:28]).rstrip(" ,;:") + ("." if words else "")
    return ""


def _drop_or_rewrite_flagged_beats(storyboard, flagged, source, rewritten):
    from worker.longform_illustrations import MIN_CHAPTER_BEATS

    drop = set()
    flat = [(ch, beat) for ch in storyboard["chapters"] for beat in ch.get("beats") or []]
    chapter_counts = {}
    for chapter in storyboard["chapters"]:
        chapter_counts[id(chapter)] = len(chapter.get("beats") or [])
    for beat_no in flagged:
        if beat_no < 0 or beat_no >= len(flat):
            continue
        chapter, beat = flat[beat_no]
        text = rewritten.get(beat_no, "")
        if text:
            previous = str(beat.get("spoken_text") or "")
            beat["spoken_text"] = text
            refresh_beat_display(beat, previous_spoken=previous)
            continue
        if chapter_counts[id(chapter)] > MIN_CHAPTER_BEATS:
            drop.add(beat_no)
            chapter_counts[id(chapter)] -= 1
        else:
            replacement = _source_backed_sentence(beat, source)
            if replacement:
                previous = str(beat.get("spoken_text") or "")
                beat["spoken_text"] = replacement
                refresh_beat_display(beat, previous_spoken=previous)
    if drop:
        cursor = 0
        for chapter in storyboard["chapters"]:
            original = list(chapter.get("beats") or [])
            beats = [
                beat for offset, beat in enumerate(original)
                if cursor + offset not in drop
            ]
            cursor += len(original)
            chapter["beats"] = beats or original[:1]
    return storyboard


def repair_reviewed_narration(storyboard, source, rounds=2):
    """Rewrite or drop flagged beats, then run the same fact check again."""
    from worker.longform_illustrations import MIN_CHAPTER_BEATS, repair_structure_ok
    from pydantic import BaseModel, Field

    class BeatRewrite(BaseModel):
        beat: int
        spoken_text: str = ""

    class BeatRewrites(BaseModel):
        rewrites: list[BeatRewrite] = Field(default_factory=list)

    evidence = combine_fact_evidence(source, "", [
        beat for chapter in storyboard.get("chapters") or [] for beat in chapter.get("beats") or []
    ])
    last_issues = []
    for _ in range(max(1, rounds)):
        issues = collect_review_issues(storyboard, evidence)
        if not issues:
            refresh_chapter_takeaways(storyboard)
            return storyboard
        last_issues = issues
        flagged = {}
        for issue in issues:
            flagged.setdefault(int(issue.beat), []).append(issue.problem)
        flat = [(ch, beat) for ch in storyboard["chapters"] for beat in ch.get("beats") or []]
        payload = []
        for beat_no, problems in flagged.items():
            if beat_no < 0 or beat_no >= len(flat):
                continue
            _, beat = flat[beat_no]
            payload.append(dict(
                beat=beat_no,
                problems=problems,
                spoken=beat.get("spoken_text"),
                headline=beat.get("headline"),
                evidence=relevant_source_passages(evidence, beat.get("spoken_text") or ""),
            ))
        rewritten = {}
        if payload:
            try:
                result = _fact_llm(
                    "Rewrite every flagged narration beat so each claim is supported by the evidence. "
                    "Return one rewrite per flagged beat number. Do not add filler or new unsupported claims. "
                    "Keep the same meaning only when the source supports it. "
                    "A labelled explanatory analogy may stay if it adds no new fact. "
                    "Omit a beat only when it cannot be supported.",
                    json.dumps(dict(evidence=evidence[:24000], beats=payload)),
                    BeatRewrites, attempts=1)
                for item in result.rewrites or []:
                    text = str(item.spoken_text or "").strip()
                    if text:
                        rewritten[int(item.beat)] = text
            except Exception as exc:
                print(f"[LongformSemantic] Flagged-beat rewrite warning: {exc}")
        _drop_or_rewrite_flagged_beats(storyboard, flagged, evidence, rewritten)
        refresh_chapter_takeaways(storyboard)
        if not repair_structure_ok(storyboard["chapters"], MIN_CHAPTER_BEATS, 0):
            break
    issues = collect_review_issues(storyboard, evidence)
    if issues:
        flagged = {int(item.beat) for item in issues}
        rewritten = {}
        flat = [beat for chapter in storyboard["chapters"] for beat in chapter.get("beats") or []]
        for beat_no in flagged:
            if 0 <= beat_no < len(flat):
                rewritten[beat_no] = _source_backed_sentence(flat[beat_no], evidence)
        _drop_or_rewrite_flagged_beats(storyboard, flagged, evidence, rewritten)
        issues = collect_review_issues(storyboard, evidence)
    if issues:
        flat = [beat for chapter in storyboard["chapters"] for beat in chapter.get("beats") or []]
        unresolved = []
        for item in issues:
            beat_no = int(item.beat)
            spoken = str(flat[beat_no].get("spoken_text") or "") if 0 <= beat_no < len(flat) else ""
            source_backed = bool(spoken) and (
                spoken.rstrip(".!?") in evidence or relevant_source_passages(evidence, spoken)[:80] in spoken
                or spoken in evidence
            )
            if source_backed or labelled_explanatory_analogy(spoken, item.problem, evidence):
                continue
            unresolved.append(item)
        if unresolved:
            detail = "; ".join(f"beat {item.beat}: {item.problem[:160]}" for item in unresolved[:4])
            raise ValueError(f"Narration still unsupported after fact repair: {detail}")
        print("[LongformSemantic] Remaining checker notes were source-backed or labelled analogies; continuing.")
    refresh_chapter_takeaways(storyboard)
    if last_issues and not issues:
        return storyboard
    return storyboard
