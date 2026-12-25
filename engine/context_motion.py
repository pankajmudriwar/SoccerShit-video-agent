"""Full-bleed editorial Shorts. Only escaped labels reach SVG, never model code."""
from html import escape
import re

BLUE, INK, PAPER, LIME, HOT, SKY = '#2445eb', '#121a30', '#f6f5ec', '#d6ff46', '#ff603b', '#b6caff'
PALETTES = [(BLUE, PAPER, LIME), (PAPER, INK, BLUE), (INK, PAPER, LIME),
            (PAPER, INK, BLUE), (BLUE, PAPER, LIME), (PAPER, INK, BLUE), (INK, PAPER, LIME)]


def label(x, y, value, color, size=42, width=810, mono=False, anchor='start'):
    face = 'monospace' if mono else 'Inter, Arial, sans-serif'
    tracking = 0 if mono else -0.052 * size
    return (f'<text x="{x}" y="{y}" fill="{color}" font-family="{face}" '
            f'font-size="{size}" font-weight="{700 if mono else 900}" letter-spacing="{tracking}" '
            f'text-anchor="{anchor}" data-fit="{width}">{escape(value)}</text>')


def box(x, y, w, h, color, r=24):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"/>'


def dot(x, y, r, color):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>'


def path(d, color, width=16):
    return f'<path d="{d}" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'


def group(role, body):
    return f'<g class="cm-{role}">{body}</g>'


def cube(x, y, color, edge):
    return (f'<g transform="translate({x} {y})"><path d="M0 -110 100 -55V55L0 110 -100 55V-55Z" fill="{color}"/>'
            + path('M-98 -54 0 0 98 -54M0 0V108M-50 -82 50 -27V15', edge, 10) + '</g>')


def art(kind, a, b, bg, fg, accent, command):
    """Local coordinates 900 × 620. Each action has a subject, motion and result."""
    surface = PAPER if bg == INK else INK
    ink = INK if surface == PAPER else PAPER
    signal = BLUE if surface == PAPER else LIME
    first = label(40, 62, a, fg, 35, 800, True)
    result = box(36, 488, 828, 110, accent, 18) + label(72, 561, b, bg, 59, 746)
    cross = dot(715, 273, 96, HOT) + path('M675 233l80 80m0 -80 -80 80', INK, 22)
    if kind == 'scan':
        field = ''.join(box(40+x*24, 100+y*24, 15, 15, SKY if bg != PAPER else BLUE, 2)
                        for y in range(15) for x in range(35))
        lens = (path('M500 318l126 126', INK, 54) + path('M500 318l126 126', LIME, 32)
                + dot(428, 246, 119, INK) + dot(428, 246, 107, LIME) + dot(428, 246, 86, BLUE)
                + label(428, 285, '?', PAPER, 114, 110, anchor='middle'))
        return first + field + group('travel', lens) + group('result', result)
    if kind in ('terminal', 'command', 'logs'):
        shell = box(20, 28, 860, 552, INK if bg != INK else '#243153', 32)
        shell += ''.join(dot(72+i*39, 82, 12, c) for i, c in enumerate((HOT, LIME, SKY)))
        shell += label(836, 94, a, SKY, 30, 570, True, 'end')
        shell += path('M56 134H841', '#506184', 3)
        if kind == 'logs':
            for i in range(6):
                y = 171 + i*63
                shell += group('row', box(62, y, 122, 24, SKY, 5) + box(215, y, [380,490,315,422,540,356][i], 24, '#7188b5', 5))
            return shell + group('result', box(48, 322, 803, 81, HOT, 10) + label(78, 379, b, INK, 49, 730, True))
        shell += label(62, 237, '❯', LIME, 54, 55) + label(130, 235, command or b, PAPER, 48, 660, True)
        if b == '--previous':
            shell += label(806, 235, chr(92), PAPER, 42, 32, True)
            shell += group('result', label(130, 357, b, LIME, 68, 683, True))
            b = 'Previous instance'
        shell += group('cursor', box(66, 311, 32, 62, LIME, 1))
        return shell + group('result', box(57, 423, 788, 115, LIME, 15)
                             + label(93, 501, b if command else a, INK, 60, 708, True))
    if kind in ('move', 'flow', 'store'):
        left = (cube(180, 267, accent, bg) if kind == 'move' else
                box(31, 134, 275, 260, surface) + path('M99 199l70 65 -70 65M180 328h65', ink, 24))
        right = ''
        if kind == 'store':
            for y in (303, 220, 137):
                right += (box(580, y, 283, 82, BLUE if bg != BLUE else SKY, 0)
                          + f'<ellipse cx="721" cy="{y+82}" rx="141" ry="38" fill="{BLUE if bg != BLUE else SKY}"/>'
                          + f'<ellipse cx="721" cy="{y}" rx="141" ry="38" fill="{surface}"/>'
                          + dot(646, y+62, 10, LIME))
        else:
            right = box(585, 134, 275, 260, surface) + cube(722, 264, sky_color(bg), surface)
        arrow = path('M350 264H544M503 224l41 40 -41 40', fg, 12)
        return (left + label(177, 524, a, fg, 49, 350, anchor='middle') + arrow
                + group('packet', dot(373, 264, 23, HOT))
                + group('result', right + label(720, 524, b, accent, 49, 350, anchor='middle')))
    if kind in ('crash', 'node', 'chip'):
        if kind == 'crash':
            pulse = path('M48 271H185L240 179 314 391 387 105 459 327 520 271H820', accent, 30)
            return first + group('draw', pulse) + group('result', cross + result)
        pins = ''.join(path(f'M{x} 119v65M{x} 379v65', fg, 18) for x in range(300, 605, 60))
        return (first + pins + box(166, 162, 568, 240, surface, 38)
                + group('float', cube(450, 282, signal, surface)) + group('result', result))
    if kind in ('access', 'expired'):
        key = dot(202, 265, 131, accent) + dot(202, 265, 50, bg) + path('M311 265H625M470 266V337M562 266V321', accent, 62)
        seal = cross if kind == 'expired' else dot(715, 273, 96, surface) + path('M663 274l35 35 64 -75', signal, 19)
        return first + group('float', key) + group('result', seal + result)
    if kind == 'receipt':
        slip = box(157, 40, 546, 499, surface, 9) + label(198, 134, a, ink, 55, 455)
        slip += ''.join(box(198, 194+i*58, w, 19, ink, 4) for i, w in enumerate([412,300,370,220,293]))
        return ('<g transform="rotate(-7 430 315)">' + slip + '</g>'
                + group('result', '<g transform="rotate(9 580 400)">' + box(260, 328, 588, 160, HOT, 9)
                        + label(300, 433, b, INK, 76, 508, True) + '</g>'))
    if kind in ('file', 'gone'):
        pages = ''.join(box(x, y, 398, 374, c, 14) for x,y,c in [(313,43,HOT),(278,77,SKY),(239,110,surface)])
        pages += ''.join(box(279, 168+i*58, w, 22, ink, 3) for i,w in enumerate([294,230,300,160,254]))
        return (group('vanish' if kind == 'gone' else 'float', pages)
                + label(450, 592, a, fg, 50, 800, anchor='middle')
                + group('result', box(319, 231, 511, 124, HOT if kind == 'gone' else signal)
                        + label(358, 313, b, INK if kind == 'gone' else surface, 61, 430)))
    if kind == 'search':
        field = box(21, 52, 858, 158, surface, 79) + dot(108, 123, 37, ink) + dot(108, 123, 28, surface)
        field += path('M135 150l30 30', ink, 10) + label(203, 155, a, signal, 65, 610, True)
        return field + group('result', box(21, 286, 858, 249, surface)
                             + label(68, 365, 'MATCH', signal, 32, 450, True) + label(68, 477, b, ink, 92, 760))
    # Paired claims and checklists use independent rows and a connecting arrow.
    rows = ''
    for i, value in enumerate((a, b)):
        y = 48+i*338
        fill, color = (surface, ink) if not i else (accent, bg)
        rows += group('result' if i else 'float', box(25, y, 850, 182, fill)
                      + dot(124, y+91, 54, color)
                      + label(124, y+110, str(i+1) if kind == 'steps' else 'AB'[i], fill, 51, 84, anchor='middle')
                      + label(211, y+112, value, color, 62, 610))
    return rows + group('draw', path('M450 262v87M415 316l35 35 35 -35', fg, 13))


def sky_color(bg):
    return BLUE if bg == INK else SKY


def captions(words, fg):
    chunks = []
    for w in words:
        if (not chunks or len(chunks[-1]) == 4 or re.search(r'[.!?,:]$', chunks[-1][-1]['w'])
                or sum(len(x['w']) + 1 for x in chunks[-1]) + len(w['w']) > 25):
            chunks.append([])
        chunks[-1].append(w)
    out = ''
    for chunk in chunks:
        spans = ' '.join(f'<tspan data-at="{float(w["t"])}">{escape(w["w"])}</tspan>' for w in chunk)
        out += (f'<text class="cm-caption" opacity="0" x="470" y="1280" text-anchor="middle" '
                f'data-fit="865" font-weight="900" font-size="70" letter-spacing="-3" fill="{fg}">{spans}</text>')
    return out


def render(beat, shot, i, count, brand):
    bg, fg, accent = PALETTES[i % len(PALETTES)]
    a, b = shot.subject, shot.outcome
    command = re.search(r'\bkubectl logs [\w.-]+ -c [\w-]+(?: --previous)?', beat['text'])
    cmd = command[0].removesuffix(' --previous') if command else ''
    visual = art(shot.kind, a, b, bg, fg, accent, cmd)
    brand = brand.strip().lstrip('@') or 'FetchUp'
    if brand.lower().replace(' ', '') in ('soccershit', 'openstackdaily'):
        brand = 'FetchUp'
    content = (dot(22, 33, 17, accent) + label(58, 45, brand.upper(), fg, 32, 528, True)
               + label(924, 45, shot.chapter.upper(), fg, 31, 318, True, 'end')
               + path('M10 77H930M10 1400H930', fg, 3)
               + '<g class="cm-headline">' + label(4, 231, shot.top, fg, 142, 918) + ' '
               + group('emphasis', label(4, 366, shot.bottom, accent, 142, 918)) + '</g>'
               + '<g transform="translate(20 440)">' + group('art', visual) + '</g>'
               + captions(beat['words'], fg)
               + label(10, 1448, 'FIELD NOTES   /   TECH EXPLAINED', fg, 24, 682, True)
               + label(923, 1448, f'{i+1:02d} / {count:02d}', fg, 24, 185, True, 'end'))
    markup = (f'<div style="position:absolute;inset:0;background:{bg}">'
              '<svg class="cm-page" width="940" height="1470" style="position:absolute;top:150px;left:70px;overflow:visible" '
              'font-family="Inter, Arial, sans-serif" xmlns="http://www.w3.org/2000/svg">'
              + content + '</svg></div>')
    cue = next((w['t'] for w in beat['words'] if w['w'].strip('.,?!').lower() == shot.trigger.lower()), beat['mid'])
    reveal = min(max(cue - .12, beat['start'] + .42), beat['cut_sec'] - .95)
    js = f"""
    const page=document.querySelector('#scene{i+1} .cm-page'), dur={beat['cut_sec']}-st;
    const accent='{accent}', fg='{fg}', reveal={reveal};
    """ + """
    const all = selector => [...page.querySelectorAll(selector)];
    // Fit once against the actual font. SVG textLength avoids platform-specific overflow.
    all('[data-fit]').forEach(el=>{
      const max=+el.dataset.fit;
      if(el.getComputedTextLength()>max){
        el.setAttribute('lengthAdjust','spacingAndGlyphs');
        el.setAttribute('textLength',max);
      }
    });
    const tween=(name,from,to,at=st)=>all('.cm-'+name).forEach(el=>tl.fromTo(el,from,to,at));
    tween('emphasis',{y:i===0?0:30,opacity:i===0?1:.65},{y:0,opacity:1,duration:i===0?.01:.35,ease:'power3.out'});
    tween('art',{scale:.91,transformOrigin:'50% 50%'},{scale:1.025,duration:dur,ease:'power1.out'});
    tween('result',{scale:.76,opacity:0,y:33,transformOrigin:'50% 50%'},
          {scale:1,y:0,opacity:1,duration:.44,ease:'back.out(1.65)'},reveal);
    tween('travel',{x:-230,y:-10},{x:210,y:62,duration:dur,ease:'power1.inOut'});
    tween('float',{y:25,rotation:-4,transformOrigin:'50% 50%'},{y:-12,rotation:1,duration:dur,ease:'sine.inOut'});
    tween('packet',{x:0},{x:155,duration:dur/3,repeat:2,ease:'power1.inOut'});
    tween('vanish',{opacity:1,y:0},{opacity:.13,y:74,duration:.53},reveal);
    tween('cursor',{opacity:1},{opacity:.08,duration:dur/9,yoyo:true,repeat:8});
    all('.cm-draw path').forEach(el=>{
      const n=el.getTotalLength();
      tl.fromTo(el,{strokeDasharray:n,strokeDashoffset:n},{strokeDashoffset:0,duration:Math.max(.5,reveal-st)},st);
    });
    all('.cm-row').forEach((el,k)=>tl.fromTo(el,{x:-40,opacity:0},{x:0,opacity:1,duration:.26},st+k*dur*.073));
    let last,active;
    all('.cm-caption').forEach((line,index)=>{
      [...line.children].forEach((span,k)=>{
        const at=index+k===0?st:Math.max(st,+span.dataset.at);
        if(k===0){
          if(last) tl.set(last,{opacity:0},at);
          tl.set(line,{opacity:1},at);
          last=line;
        }
        if(active) tl.set(active,{fill:fg},at);
        tl.set(span,{fill:accent},at);
        active=span;
      });
    });
    """
    return markup, js
