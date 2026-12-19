import json,sys
from pathlib import Path
from worker.refund_episode import storyboard
s=storyboard()
beats=[b for c in s['chapters'] for b in c['beats']]
starts=[8*i for i in range(43)]
if len(sys.argv)>1:
    source=json.load(open(sys.argv[1]))
    starts=[]
    for c in source['chapters']:
        for b in c['beats']:
            if b.get('visual'): starts.append(b['start_sec'])
    starts.append(source['total_duration_sec'])
    print(starts,source['chapter_timestamps_text'])
assert len(starts)==43
shots=[dict(start=starts[i],end=starts[i+1],kind=b['visual'],top=b['top'],bottom=b['bottom']) for i,b in enumerate(beats)]
Path('remotion/src/episode.json').write_text(json.dumps(shots,indent=1))
