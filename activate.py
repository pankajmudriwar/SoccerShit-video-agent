import json
from datetime import datetime,timedelta
from worker.companion import Companion,now,digest
from worker.config import get_supabase_admin
from worker.release_policy import APPROVED,eligible,preflight
from publication.production_window import collect
from publication.monitor import persist
sb=get_supabase_admin()
id='643aa3cb-081c-44dc-9971-078e226774ef'
def fetch(key):
    return sb.table('video_jobs').select('*').eq('id',key).single().execute().data
job=fetch(id)
c=Companion(sb,job)
assert digest(c.bucket.download(id+'/preview.json'))==APPROVED
assert c.state['url']=='https://www.fetchup.xyz/git-stash-untracked-files/' and c.state['post']==2704
assert job['yt_description'].count(c.state['url'])==1
ids=['d7b6552f-3054-4822-8b3b-9b9577eeec09','e34dbe45-8423-4b23-9654-e97f20ce692a','2b2dd680-2d95-40a8-be14-72047447ad68','651aec25-f738-41f2-80a5-aa51e68b8c3e']
for old in ids:
    x=Companion(sb,fetch(old))
    assert x.get('recovery.json') and not x.state.get('url') and x.state['validation']=='hold'
report=collect()
persist('production-15',report)
print('CHECK monitoring',len(report['records']))
key='policy/smart.json'
stamp=now()
record=dict(enabled=True,validatedAt=stamp,post=2704,revision=APPROVED,verification_run=50969830908,scope='new_companions_only')
if not any(o['name']=='smart.json' for o in c.bucket.list('policy')):
    c.bucket.upload(key,json.dumps(record).encode(),file_options={'upsert':'false','content-type':'application/json','cache-control':'0'})
policy=json.loads(c.bucket.download(key))
assert eligible(policy,(datetime.fromisoformat(policy['validatedAt'])+timedelta(seconds=1)).isoformat(),'smart_auto')
print('CHECK active',policy['enabled'],policy['validatedAt'])
for old in ids+[id]:
    assert not preflight(sb,old)
print('CHECK approval and all four recoveries excluded')
