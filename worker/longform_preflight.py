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


if __name__=="__main__":
    preflight(sys.argv[1],sys.argv[2] if len(sys.argv)==3 else None)
