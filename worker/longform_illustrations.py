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


MIN_BEAT_WORDS = 8
# After repair, a chapter may keep 2 grounded beats. Three-beat model acts are accepted at generation.
MIN_CHAPTER_BEATS = 2
# About two minutes at the documentary pace. Shorter than the 5-7 minute target is allowed when the source is thin.
MIN_SCRIPT_WORDS = 300
TEMPLATE_PHRASES = (
    "adds this detail",
    "keeps a separate point",
    "distinct point in",
    "separate from the earlier recap",
    "That shift reshapes how",
)


def _split_sentences(text):
    return [part.strip() for part in re.split(r'(?<=[.!?])\s+', str(text or "")) if part.strip()]


def _word_count(chapters):
    return sum(len(str(beat.get("spoken_text") or "").split()) for chapter in chapters for beat in chapter.get("beats") or [])


def drop_repeated_sentences(chapters):
    """Keep the first copy of a repeated sentence and drop later copies. Add no new wording."""
    seen = set()
    for chapter in chapters:
        for beat in chapter.get("beats") or []:
            kept = []
            for sentence in _split_sentences(beat.get("spoken_text")):
                tokens = norm(sentence)
                key = tuple(tokens[:12]) if len(tokens) >= 8 else None
                if key and key in seen:
                    continue
                if key:
                    seen.add(key)
                kept.append(sentence)
            beat["spoken_text"] = " ".join(kept).strip()
            cues = []
            spoken = beat["spoken_text"].lower()
            for cue in beat.get("cue_phrases") or []:
                phrase = str(cue.get("phrase") or "").strip()
                if phrase and phrase.lower() in spoken:
                    cues.append(cue)
            if "cue_phrases" in beat:
                beat["cue_phrases"] = cues
    return chapters


def _beat_too_thin(beat):
    return len(str(beat.get("spoken_text") or "").split()) < MIN_BEAT_WORDS


def prune_thin_beats(chapters, min_chapter_beats=1):
    """Remove or merge beats left empty or too short. Never remove a chapter's only beat."""
    for chapter in chapters:
        beats = list(chapter.get("beats") or [])
        if not beats:
            continue
        kept = []
        for index, beat in enumerate(beats):
            if not _beat_too_thin(beat):
                kept.append(beat)
                continue
            remaining_after = len(beats) - index - 1
            survivors_if_removed = len(kept) + remaining_after
            if survivors_if_removed < max(1, min_chapter_beats):
                kept.append(beat)
                continue
            leftover = str(beat.get("spoken_text") or "").strip()
            if leftover:
                if kept:
                    kept[-1]["spoken_text"] = f"{kept[-1].get('spoken_text', '')} {leftover}".strip()
                elif remaining_after:
                    nxt = beats[index + 1]
                    nxt["spoken_text"] = f"{leftover} {nxt.get('spoken_text', '')}".strip()
                else:
                    kept.append(beat)
            # Empty leftovers are removed when the chapter still has another beat.
        chapter["beats"] = kept or beats[:1]
    return chapters


def repair_structure_ok(chapters, min_chapter_beats=1, min_words=0):
    if not chapters:
        return False
    for chapter in chapters:
        beats = chapter.get("beats") or []
        if len(beats) < max(1, min_chapter_beats):
            return False
        if any(not str(beat.get("spoken_text") or "").strip() for beat in beats):
            return False
    return _word_count(chapters) >= min_words


def uniquify_repeated_narration(chapters, min_chapter_beats=1, min_words=0):
    """Last-resort repeat repair: drop later duplicates, then merge or remove thin beats."""
    drop_repeated_sentences(chapters)
    prune_thin_beats(chapters, min_chapter_beats=min_chapter_beats)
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
