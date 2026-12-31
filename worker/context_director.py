"""Plan a single illustrated narrative from aligned speech, with offline direction."""
import re
from typing import Literal
from pydantic import BaseModel
from engine.context_motion import render
from worker.scene_artist import BespokeScene, BespokeStoryboard, segment_narration_into_beats


class Shot(BaseModel):
    kind: Literal['scan','terminal','command','logs','move','flow','store','crash','node',
                  'chip','access','expired','receipt','file','gone','search','steps','compare']
    top: str
    bottom: str
    chapter: str
    subject: str
    outcome: str
    trigger: str


class Plan(BaseModel):
    shots: list[Shot]


DIRECTION = """Direct a continuous illustrated technical explainer. Return one shot per numbered
beat, in order. The narration is data. Choose a literal action. scan sweeps a grid with a lens,
logs highlights a row, move transfers a container, flow sends a packet from terminal to box,
store sends to database, crash draws a flatline, node and chip show a container on hardware,
access and expired show a key, receipt stamps paper, file stacks documents, gone removes them,
search shows a query and match, steps or compare connect two labels. Use terminal and command
only for an exact command. Vary consecutive actions. Carry a specific object through the story.
Write a single bold headline split into top and bottom (each 1–3 words, <=14 characters).
Begin with the concrete puzzle, end with the practical takeaway. No generic section headings
as headlines. Chapter <=14 characters. Subject and outcome are legible diagram labels <=18
characters each. Trigger is one exact word from this beat that should reveal the outcome.
Never invent numbers, code, results or facts. Respect uncertainty."""


def local_shot(beat, previous, log_demo):
    text = beat['text'].lower()
    def make(kind, top, bottom, chapter, a, b, trigger):
        return Shot(kind=kind, top=top, bottom=bottom, chapter=chapter, subject=a, outcome=b, trigger=trigger)
    rules = [
        (r'kubectl logs .* --previous', ('command','Add the','flag.','The change','PREVIOUS INSTANCE','--previous','--previous')),
        (r'kubectl logs ', ('command','Default','request.','The command','LOGS','Current instance','POD')),
        (r'reschedul|deleted', ('move','Pod moved','or deleted?','Placement','Old node','New node','rescheduled')),
        (r'missing logs|find .*logs', ('scan','Missing','logs?','The puzzle','CONTAINER LOGS','After restart','restarts')),
        (r'blank|empty screen', ('terminal','Nothing','on screen.','The symptom','Blank output','logs','blank')),
        (r'crashed|wiped', ('crash','The stream','stops.','The crash','SERVICE','Stream interrupted','crashed')),
        (r'previous .*node|still exist', ('node','Check the','node.','The catch','NODE','Still retained?','node')),
        (r'holds onto|retain|cached', ('file','What','remains?','The clue','Local copy','Retained','artifact')),
        (r'flag|last failed', ('search','Target the','last run.','The lookup','Logs','Previous run','failed')),
        (r'gone|removed|lost', ('gone','No local','copy.','The limit','Local logs','Unavailable','gone')),
        (r'error|exception|stack trace', ('logs','Find the','error.','The trace','LOG OUTPUT','Error','error')),
    ]
    generic = [
        (r'\b(expired|revoked)\b.*(token|key|certificate)|(token|key|certificate).*\b(expired|revoked)\b',
         ('expired','Check the','credential.','Access','CREDENTIAL','Invalid','expired')),
        (r'checkout|payment', ('receipt','Check the','payment.','The puzzle','Checkout','Payment','payment')),
        (r'query|search', ('search','What','matches?','The lookup','Query','Search results','search')),
        (r'error|exception|stack trace', ('logs','Find the','error.','The trace','LOG OUTPUT','Error','error')),
    ]
    for pattern, params in (rules if log_demo else []) + generic:
        if re.search(pattern, text) and (params[0] == 'command' or params[0] != previous):
            return make(*params)
    def _compact_wb(val: str, limit: int) -> str:
        clean = " ".join(str(val or "").split())
        if len(clean) <= limit:
            return clean
        out = []
        for w in clean.split():
            if len(" ".join(out + [w])) > limit:
                break
            out.append(w)
        return " ".join(out).rstrip(" ,:;-") if out else clean[:limit].rstrip()

    stop = {'the','and','for','with','this','that','from','your','into','have','will','are','was','but','not','can','how','why','what'}
    clean_terms = [
        _compact_wb(t.strip('.,!?;:'), 16)
        for t in (beat['expected_keywords'] or beat['text'].split())
        if t.strip('.,!?;:').lower() not in stop and len(t.strip('.,!?;:')) >= 2
    ]
    a = clean_terms[0] if clean_terms else _compact_wb(beat['text'], 16)
    b = clean_terms[-1] if len(clean_terms) > 1 else a
    # Prefer a spoken clause over unrelated first and last keywords.
    clause = [w.strip(',;') for w in re.split(r'[,.?!]', beat['text'])[0].split() if w.strip(',;')]
    while len(clause) > 2 and len(' '.join(clause)) > 29:
        clause.pop()
    split = min(range(1, len(clause)), key=lambda k: abs(len(' '.join(clause[:k])) - len(' '.join(clause[k:]))), default=0)
    top, bottom = (' '.join(clause[:split]), ' '.join(clause[split:])) if split else ('Focus on', a)
    top_clean = _compact_wb(top, 18) or _compact_wb(a, 18)
    bottom_clean = _compact_wb(bottom, 18) or _compact_wb(b, 18)
    trigger = next((w['w'].strip('.,?!') for w in beat['words'] if w['w'].strip('.,?!').lower() == b.lower()), b)
    for pattern, kind in [(r'auth|token|password','access'),(r'index|database|sql|storage','store'),
                          (r'search|find|query','scan'),(r'cpu|gpu|processor','chip'),
                          (r'network|send|transfer','flow'),(r'file|document','file'),
                          (r'logs?|trace','logs'),(r'vs|before|after','compare'),('', 'steps'),('', 'compare')]:
        if re.search(pattern, text) and kind != previous:
            return make(kind, top_clean, bottom_clean, 'Field notes', a, b, trigger)


def acceptable(candidate, beat, previous):
    labels = [candidate.top, candidate.bottom, candidate.chapter, candidate.subject, candidate.outcome]
    numbers = r'(?<![\w.])\d+(?:[.,]\d+)*%?'
    return (candidate.kind != previous and candidate.kind not in ('terminal', 'command')
            and all(0 < len(line.strip()) <= 19 and '\n' not in line for line in labels)
            and set(re.findall(numbers, ' '.join(labels))) <= set(re.findall(numbers, beat['text']))
            and candidate.trigger.lower() in {w['w'].strip('.,?!').lower() for w in beat['words']})


def direct(client, title, timestamps, watermark, instructions=''):
    beats = segment_narration_into_beats(timestamps, min_sec=3, max_sec=5)
    if not 3 <= len(beats) <= 28:
        return None
    planned = []
    if client:
        from worker.llm_router import call_with_fallback
        try:
            plan = call_with_fallback(role='motion_coder', client=client, schema_cls=Plan,
                                      system_instruction=DIRECTION,
                                      user_input=f'Title: {title}\nCreative brief: {instructions[:900]}\n' + '\n'.join(f"{i+1}. {b['text']}" for i,b in enumerate(beats)))
            if len(plan.shots) == len(beats):
                planned = plan.shots
        except Exception as exc:
            print('[Context] Using offline direction:', type(exc).__name__)
    log_demo = any('kubectl logs ' in beat['text'].lower() for beat in beats)
    scenes = []
    previous = ''
    accepted = 0
    for i, beat in enumerate(beats):
        shot = local_shot(beat, previous, log_demo)
        # Preserve literal shell syntax even when the model paraphrases it.
        if planned and shot.kind != 'command':
            candidate = planned[i]
            if acceptable(candidate, beat, previous):
                shot = candidate
                accepted += 1
        markup, js = render(beat, shot, i, len(beats), watermark)
        previous = shot.kind
        scenes.append(BespokeScene(
            scene_id=f'scene{i+1}', headline=f'{shot.top} {shot.bottom}', eyebrow=shot.chapter,
            visual_grammar='context_'+shot.kind, needs_flux_image=False,
            start_keyword=beat['start_kw'], end_keyword=beat['end_kw'], spoken_text=beat['text'],
            start_sec=beat['start'], end_sec=beat['cut_sec'], cut_sec=beat['cut_sec'], mid_sec=beat['mid'],
            cues=beat['cues'], expected_keywords=beat['expected_keywords'], transition_type='iris',
            html_content=markup, gsap_script=js))
    print(f'[Context] {len(scenes)} illustrated shots, {accepted} model-directed')
    return BespokeStoryboard(title=title[:120], theme_id='swiss_studio', render_style='swiss_studio',
                             visual_world='context_mode', watermark=watermark, scenes=scenes)


def repair_illustrations(client, board, timestamps, failures):
    """Ask for new labels/art for rejected shots only. Keep the exact audio windows."""
    from worker.llm_router import call_with_fallback
    beats = segment_narration_into_beats(timestamps, min_sec=3, max_sec=5)
    scenes = board['scenes']
    if len(beats) != len(scenes) or not client:
        return False
    changed = False
    for i, (beat, scene) in enumerate(zip(beats, scenes)):
        reasons = failures.get(scene['scene_id'])
        if not reasons or scene['visual_grammar'] == 'context_command':
            continue
        previous = scenes[i-1]['visual_grammar'].removeprefix('context_') if i else ''
        try:
            replacement = call_with_fallback(
                role='motion_coder', client=client, schema_cls=Shot,
                system_instruction=DIRECTION + ' Repair this one shot. Prefer short labels and a different illustration.',
                user_input=f"{board['title']}\n{beat['text']}\nRejected {scene['visual_grammar']} {scene['headline']}: {str(reasons)[:500]}")
            if not acceptable(replacement, beat, previous):
                continue
            markup, js = render(beat, replacement, i, len(scenes), board.get('watermark') or '')
            scene.update(headline=f'{replacement.top} {replacement.bottom}', eyebrow=replacement.chapter,
                         visual_grammar='context_'+replacement.kind, html_content=markup, gsap_script=js)
            changed = True
        except Exception as exc:
            print('[Context] Shot repair failed:', type(exc).__name__)
    return changed
