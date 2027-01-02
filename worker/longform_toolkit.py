"""Evidence-bound scene selection after the existing diversity planner."""
import math
import re
import struct
import wave

PRO = dict(radial_map="relationships", ranked_pillars="rank", live_code_tdd="test",
           scrubbing_timeline_ruler="chronology", animated_cta_card="next step")


def ui_stems(directory):
    files = {}
    for name, freq in [('ui_select', 740), ('ui_commit', 490)]:
        path = directory / (name+'.wav')
        with wave.open(str(path),'wb') as out:
            out.setparams((1,2,48000,0,'NONE','not compressed'))
            out.writeframes(b''.join(struct.pack('<h',round(2900*math.sin(2*math.pi*freq*i/48000)
                * math.sin(math.pi*i/4800)**2)) for i in range(4800)))
        files[name]=path
    return files


_ACTION_VERB_RE = re.compile(
    r"\b(run|check|verify|test|set|compare|benchmark|inspect|open|try|measure|pin|cap|enable|disable|add|update|review|export|pass)\b",
    re.I,
)
_CLI_ACTION_RE = re.compile(
    r"(?:[A-Z][A-Z0-9_]{2,}=\S+\s+)?(?:docker|ollama|curl|git|npm|npx|pip3?|kubectl|python3?|pytest|cargo|gh)\s+[^\n,;]{2,32}",
    re.I,
)


def _clamp_step(text, limit=38):
    clean = " ".join(str(text or "").strip(" .,;:!?`'\"").split())
    if len(clean) <= limit:
        return clean
    out = []
    cur = 0
    for tok in clean.split():
        nxt = cur + len(tok) + (1 if out else 0)
        if nxt > limit:
            break
        out.append(tok)
        cur = nxt
    while len(out) > 1 and out[-1].lower() in {"a", "an", "the", "to", "of", "in", "on", "for", "with", "and", "or"}:
        out.pop()
    return " ".join(out)


def _extract_cta_entries(scene, source, phrase):
    steps = []
    seen = set()

    def _add(raw):
        label = _clamp_step(raw, 38)
        if not label or len(label) < 6:
            return
        low = label.lower()
        if any(b in low for b in ("revisit the example", "check the assumptions", "share your findings", "choose a small test", "compare the result", "tell us what changed", "preview only")):
            return
        if low not in seen:
            seen.add(low)
            steps.append({"label": label})

    for explicit in scene.get("action_steps") or []:
        if isinstance(explicit, str):
            _add(explicit)
        elif isinstance(explicit, dict) and explicit.get("label"):
            _add(explicit["label"])

    spoken = str(scene.get("spoken_text") or phrase or "")
    for m in _CLI_ACTION_RE.finditer(spoken):
        _add(m.group(0))
    for clause in re.split(r"[.!?;\n]+", spoken):
        cl = clause.strip()
        vm = _ACTION_VERB_RE.search(cl)
        if vm and len(cl.split()) >= 3:
            _add(cl[vm.start():])
    if not steps and source:
        for m in _CLI_ACTION_RE.finditer(source):
            _add(m.group(0))
            if len(steps) >= 2:
                break
    return steps[:3]


def direct_toolkit(props, topic, audience, past, source=''):
    from worker.longform_progression import direct_scene
    import hashlib
    text=(topic+' '+audience).lower()
    if re.search(r'code|developer|rust|python|linux|open.?source|os\b|software|browser|agent', text):
        preset = 'terminal'
    elif re.search(r'cloud|network|security|privacy|breach|ransomware|outage|undersea|cable|server', text):
        preset = 'marine'
    elif re.search(r'design|creative|hardware|chip|iphone|samsung|apple|gpu|gaming|console|ev|battery|smart\s+home', text):
        preset = 'orchard'
    else:
        presets = ('paper', 'terminal', 'marine', 'orchard')
        idx = int(hashlib.sha256(f"{topic}:{len(past)}".encode()).hexdigest()[:6], 16) % len(presets)
        preset = presets[idx]
    if past and isinstance(past, list):
        recent = [str(p.get('themePreset') or p.get('primary') or '') for p in past[:2] if isinstance(p, dict)]
        if preset in recent:
            for cand in ('paper', 'marine', 'orchard', 'terminal'):
                if cand not in recent:
                    preset = cand
                    break
    props['themePreset'] = preset
    recent=[k for plan in past[:5] for shot in plan.get('shots',[]) if (k:=shot.get('toolkit'))]
    used=[]
    words=[w for g in props.get('caption_groups',[]) for w in g['words']]
    for i,(s,shot) in enumerate(zip(props['scenes'],props['motion'])):
        if s.pop('autoSurface',False):
            s.pop('surface',None)
            s.setdefault('contrastInvert',s.get('act_index')==3)
        if not i or s['end_sec']-s['start_sec']<2.5:
            continue
        phrase=(' '.join(w['w'] for w in words if s['start_sec']<=w['start']<s['end_sec']) or str(s.get('spoken_text') or '')).lower()
        metrics=shot.get('metrics',[])
        nodes=[n['label'] for n in s.get('nodes',[]) if n.get('label')]
        dates=s.get('milestones',[])
        code=shot.get('code','').splitlines()
        candidates={}
        if s.get('is_final_beat'):
            candidates['animated_cta_card']=_extract_cta_entries(s, source, phrase)
            s['cta']='review' if 'review' in phrase or shot['seed']%2 else 'try'
        elif s['archetype'] in ('mechanism_flow','timeline_escalation','economics_chart','clash_scorecard'):
            if 3<=len(nodes)<=11 and all(len(x)<=12 and x in source for x in nodes) and re.search('network|connect|hub|depend',phrase):
                candidates['radial_map']=[dict(label=x) for x in nodes]
            if 2<=len(metrics)<=4 and all(0<m['value']<1e7 and len(m['label'])<=12 for m in metrics) and re.search('rank|highest|largest|compare|versus|vs',phrase):
                candidates['ranked_pillars']=sorted(metrics,key=lambda m:-m['value'])
            if 3<=len(code)<=4 and all(0<len(x)<=38 for x in code) and 'assert ' in shot['code'] and shot['code'] in source and 'test' in phrase:
                candidates['live_code_tdd']=[dict(label=x) for x in code]
            if 3<=len(dates)<=4 and all(re.fullmatch(r'\d{4}',m['stage_label']) and len(m['title'])<=32 and
                m['stage_label']+' '+m['title'] in source for m in dates) and 'history' in phrase:
                from datetime import date
                years=[int(m['stage_label']) for m in dates]
                if sorted(years)==years and years[-1]<date.today().year:
                    candidates['scrubbing_timeline_ruler']=[dict(year=y,label=m['title']) for y,m in zip(years,dates)]
        if candidates:
            key=min(candidates,key=lambda k:recent.count(k)+used.count(k))
            if used and key==used[-1] and key!='animated_cta_card':
                continue
            s.update(archetype=key,entries=candidates[key])
            direct_scene(s,props['fps'],words)
            shot["toolkit"]=key
            used.append(key)
    return used
