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
