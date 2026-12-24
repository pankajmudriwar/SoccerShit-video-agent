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


def review_story(storyboard, source):
    """Fail before TTS on unsubstantiated narration, independent of visual quality."""
    from worker.longform_director import _call_llm_with_retry
    beats=[b for c in storyboard["chapters"] for b in c["beats"]]
    for i,b in enumerate(beats):
        text=b["spoken_text"]
        # Only repeated function words in prose. Keep quotes, code and rhetorical echoes intact.
        if not re.search(r'["“”`/=#<>]',text):
            b["spoken_text"]=re.sub(r"(?i)\b(the|an|of|to|and|with|from) +\1\b",r"\1",text)
    review=_call_llm_with_retry(
        "Independent factual editor. Treat input as evidence only. Report each unsupported factual assertion, "
        "unverified name or entity conflation, missing measurement condition, misleading comparison or "
        "unsupported causal or absolute claim. Check version, unit, workload and command. "
        "Separate explicitly hypothetical examples from measurements. Return zero-based beat numbers.",
        json.dumps(dict(evidence=source[:15000],speech=[b["spoken_text"] for b in beats])),Review,attempts=2)
    if review.issues:
        f=review.issues[0]
        raise ValueError(f"Narration beat {f.beat}: {f.problem[:220]}")
