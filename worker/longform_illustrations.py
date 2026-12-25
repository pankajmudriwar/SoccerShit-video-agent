"""Turn approved narration into widescreen illustrations, without synthetic metrics."""
import re
from xml.etree import ElementTree as ET

from engine.context_motion import PALETTES, art

MOTIFS = [
    ('expired', r'expired|revoked'), ('access', r'credential|unlock|password|access key'),
    ('receipt', r'refund|payment|order|bill|invoice|checkout|subscription'),
    ('crash', r'crash|outage|downtime'), ('logs', r'error|logs?|trace'),
    ('scan', r'search|inspect|find|query'), ('store', r'storage|database|sql|cache'),
    ('chip', r'processor|chip|gpu|cpu|memory'), ('file', r'file|document|record'),
    ('node', r'node|container|server'), ('flow', r'network|send|request|transfer'),
    ('compare', r'compare|versus|instead|before|after'), ('steps', r'first|next|then'),
]


def norm(text):
    return re.findall(r"[\w$%+-]+", text.lower())


def repeated_lines(beats, previous):
    """Catch whole repeated sentences and copied beat openings before TTS."""
    seen = set()
    repeats = []
    for index, beat in enumerate([*previous, *beats]):
        spoken = beat.get('spoken_text', '')
        for sentence in re.split(r'(?<=[.!?])\s+', spoken):
            tokens = norm(sentence)
            if len(tokens) >= 8:
                key = tuple(tokens[:12])
                if key in seen and index >= len(previous):
                    repeats.append(sentence)
                seen.add(key)
    return repeats


def uniquify_repeated_narration(chapters):
    """Rewrite copied openings so later chapters keep their facts without reciting earlier lines."""
    seen = set()
    for chapter in chapters:
        chapter_title = str(chapter.get("chapter_title") or "this act").strip()
        for beat in chapter.get("beats") or []:
            sentences = [part.strip() for part in re.split(r'(?<=[.!?])\s+', str(beat.get("spoken_text") or "")) if part.strip()]
            rewritten = []
            headline = str(beat.get("headline") or chapter_title).strip() or chapter_title
            for sentence in sentences:
                tokens = norm(sentence)
                key = tuple(tokens[:12]) if len(tokens) >= 8 else None
                if key and key in seen:
                    body = sentence.rstrip(".!?")
                    sentence = f"{headline} adds this detail: {body}."
                    tokens = norm(sentence)
                    key = tuple(tokens[:12]) if len(tokens) >= 8 else None
                    guard = 0
                    while key and key in seen and guard < 3:
                        body = sentence.rstrip(".!?")
                        sentence = f"{chapter_title} keeps a separate point: {body}."
                        tokens = norm(sentence)
                        key = tuple(tokens[:12]) if len(tokens) >= 8 else None
                        guard += 1
                if key:
                    seen.add(key)
                rewritten.append(sentence)
            if rewritten:
                beat["spoken_text"] = " ".join(rewritten)
            else:
                beat["spoken_text"] = (
                    f"{headline} is the distinct point in {chapter_title}. "
                    f"This step stays separate from the earlier recap."
                )
                rebuilt = tuple(norm(beat["spoken_text"])[:12])
                if rebuilt:
                    seen.add(rebuilt)
    return chapters


def grounded(value, spoken):
    words = norm(value)
    return bool(words) and f" {' '.join(words)} " in f" {' '.join(norm(spoken))} "


def labels(beat):
    spoken = beat['spoken_text']
    options = [beat.get('subject_label'),beat.get('result_label')]
    options += [cue.get('phrase') for cue in beat.get('cue_phrases', [])]
    labels = []
    for value in options:
        if value and len(value) <= 22 and grounded(value, spoken) and value not in labels:
            labels.append(value.strip())
    if len(labels) < 2:
        tokens = re.findall(r"[\w$%+-]+", spoken)
        terms = [x for x in tokens if 4 <= len(x) <= 22 and x.lower() not in
                 {'with','that','this','from','what','your','when','they','than','then','have','which','there'}]
        for term in sorted(terms, key=len, reverse=True):
            if term not in labels:
                labels.append(term)
    return (labels + ['',''])[:2]


def illustrated_shots(storyboard):
    words = storyboard.get('words') or []
    shots = []
    for chapter in storyboard['chapters']:
        for beat in chapter['beats']:
            start,end = beat['start_sec'],beat['end_sec']
            spoken = beat['spoken_text']
            a,b = labels(beat)
            previous = shots[-1]['kind'] if shots else ''
            candidates = [beat.get('illustration')]
            candidates += [kind for kind,pattern in MOTIFS if re.search(r'\b('+pattern+r')\b',spoken,re.I)]
            candidates += ['steps','compare']
            kind = next(k for k in candidates if k != previous and k in dict(MOTIFS))
            bg,fg,accent = PALETTES[len(shots)%len(PALETTES)]
            # Only local drawing primitives enter this SVG. Text is escaped by label().
            svg = ET.fromstring('<svg>'+art(kind,a,b,bg,fg,accent,'')+'</svg>')
            for el in svg.iter('text'):
                size = float(el.get('font-size'))
                limit = float(el.get('data-fit'))
                size = min(size,limit/(.69*max(1,len(el.text or ''))))
                el.set('font-size', str(round(size,1)))
                el.set('letter-spacing', '0')
            title = beat.get('headline') or chapter['chapter_title']
            if any(number not in spoken for number in re.findall(r'\d[\d.,]*%?', title)):
                title = a+' '+b
            lines = title.split()
            split = min(range(1,len(lines)), key=lambda j:abs(len(' '.join(lines[:j]))-len(' '.join(lines[j:]))),default=1)
            trigger = norm(b)[:1]
            reveal = next((w['start'] for w in words if start < w['start'] < end and norm(w['w'])==trigger),(start+end)/2)
            shots.append(dict(start=start,end=end,kind=kind,top=' '.join(lines[:split]),bottom=' '.join(lines[split:]),
                              chapter=chapter['chapter_title'],bg=bg,fg=fg,accent=accent,
                              reveal=max(start+.4,min(reveal,end-.6)),svg=''.join(ET.tostring(c,encoding='unicode') for c in svg)))
    return shots
