import json,os,requests
from publication.monitor import articles,google,sitemap,ROOT,read_json
base=os.environ['SUPABASE_URL'].rstrip('/')
token=os.environ['SUPABASE_SERVICE_ROLE_KEY']
def get(path):
 r=requests.get(base+path,headers={'apikey':token,'Authorization':'Bearer '+token},timeout=20)
 return r.json() if r.ok else {}
report={'history':[]}
rows=get('/rest/v1/video_jobs?select=id,storyboard_json->motion_plan&id=neq.26d15691-678b-4f95-bb21-a4d27dcb441b&order=created_at.desc&limit=18')
for row in rows:
 p=row.get('motion_plan') or {}
 if not p.get('frames'): continue
 out={k:p[k] for k in ('frames','layout','transitions','primary','opening','temporal') if k in p}
 out['shots']=[{k:s.get(k) for k in ('camera','purpose','component','seed','duration','cue')} for s in p.get('shots',[])]
 report['history'].append(out)
report['count']=len(rows)
routes=read_json(ROOT+'wp-json/').get('routes',{})
report['routes']={k:v.get('methods') for k,v in routes.items() if 'surerank' in k and any(x in k for x in ['google-search-console','sitemap','index'])}
open('output.json','w').write(json.dumps(report))
