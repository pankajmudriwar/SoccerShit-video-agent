"""Anchor the episode to exact canonical starts and validate every transition."""
import json, sys
from pathlib import Path
from worker.refund_episode import storyboard
source=json.loads(Path(sys.argv[1]).read_text())
words=source['words']
beats=[b for c in storyboard()['chapters'] for b in c['beats']]
cursor=0
shots=[]
for i,b in enumerate(beats):
    tokens=b['spoken_text'].split()
    opening=[w['w'] for w in words[cursor:cursor+4]]
    assert opening==tokens[:4], (i,opening,tokens[:4])
    start=words[cursor]['start'] if i%7 else source['chapters'][i//7]['start_sec']
    cursor+=len(tokens)
    end=words[cursor]['start'] if cursor<len(words) else source['total_duration_sec']
    shots.append(dict(start=start,end=end,kind=b['visual'],top=b['top'],bottom=b['bottom']))
for i in range(1,len(shots)):
    shots[i-1]['end']=shots[i]['start']
assert cursor==len(words)
assert len(shots)==42 and all(2 < shot['end']-shot['start'] < 14 for shot in shots)
Path('remotion/src/episode.json').write_text(json.dumps(shots,indent=1))
