import json
from pathlib import Path
from worker.fetchup_motion import plan
titles=['Route an API request','Check the response','Retry only once']
labels=[['Client','Queue','Worker'],['Request','API','Response'],['Retry','Once','Stop']]
scenes=[dict(start_sec=2*i,end_sec=2*i+2,headline=t,spoken_text=' '.join(labels[i])) for i,t in enumerate(titles)]
p=plan('wide','API request architecture',scenes)
for i,s in enumerate(p['shots']):s['labels']=labels[i]
groups=[dict(start_sec=2*i,end_sec=2*i+2,words=[dict(w=w,start=2*i+j*.5,end=2*i+(j+1)*.5) for j,w in enumerate(t.split())]) for i,t in enumerate(titles)]
Path('wide.json').write_text(json.dumps(dict(fps=24,width=1920,height=1080,durationInFrames=144,total_duration_sec=6,
    scenes=[],motion=p['shots'],caption_groups=groups,transition_windows=[])))
