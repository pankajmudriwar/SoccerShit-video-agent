import json,os,requests
from publication.monitor import articles,google,sitemap,ROOT,read_json
base=os.environ['SUPABASE_URL'].rstrip('/')
token=os.environ['SUPABASE_SERVICE_ROLE_KEY']
def get(path):
 r=requests.get(base+path,headers={'apikey':token,'Authorization':'Bearer '+token},timeout=20)
 return r.json() if r.ok else {}
report={'jobs':[],'posts':[]}
for j in get('/rest/v1/video_jobs?select=id,status&created_at=gt.2026-12-22T04:18:00Z&order=created_at.desc&limit=15'):
 if j['status']=='cancelled':continue
 d=get('/storage/v1/object/authenticated/fetchup-editorial/'+j['id']+'/lifecycle.json')
 report['jobs'].append([j['id'][:8],{k:d.get(k) for k in ['mode','validation','article','wordpress','error','qa','url']}])
try:
 report['connected']='fetchup.xyz' in str(google('site').get('site',''))
 report['routes']=[k for k in (read_json(ROOT+'wp-json/') or {}).get('routes',{}) if 'surerank' in k and 'index' in k]
 links=[l for m in sitemap(ROOT+'sitemap_index.xml','sitemapindex') for l in sitemap(m,'urlset')]
 for item in articles():
  d=google('url-inspection?post_id='+str(item['id'])) if report['connected'] else {}
  report['posts'].append([item['id'],item['link'],item['link'] in links,d.get('coverageState'),d.get('lastCrawlTime')])
except Exception as e:report['problem']=type(e).__name__
open('output.json','w').write(json.dumps(report))
