from worker.companion import Companion,read,API,ROOT,digest,now
from worker.wp_blog_publisher import _wp_credentials
from worker.config import get_supabase_admin
import json,os
sb=get_supabase_admin()
id='643aa3cb-081c-44dc-9971-078e226774ef'
revision='c561ce5aeabde5859e4221d07e3537f5ee512da126e76f4c225b63f5cc20d3b3'
def job():
    return sb.table('video_jobs').select('*').eq('id',id).single().execute().data
j=job()
c=Companion(sb,j)
raw=c.bucket.download(id+'/preview.json')
r=json.loads(raw)
assert digest(raw)==c.state['revision']==revision and c.get('revision-'+revision+'.json')==r
assert r['draft']['wp_title']=='Why git stash leaves new files behind' and r['draft']['wp_slug']=='git-stash-untracked-files'
assert r['validated'] and r['script_hash']==digest(j['generated_script'].encode()) and c.state['qa'] and c.state['mode']=='manual'
assert j['storyboard_json']['meta']['qa_report']['passed']
print('CHECK revision',revision,'OK')
_,headers,tls=_wp_credentials()
assert tls
def matches():
    page=read(API+'posts?context=edit&status=any&per_page=100&_fields=id,slug,title',headers)
    assert int(page.headers['X-WP-TotalPages'])==1
    return [a['id'] for a in page.json() if 'git stash' in (a['title']['raw']+' '+a['slug']).replace('-',' ').lower()]
prior=matches()
print('CHECK matches',prior)
assert not prior or (len(prior)==1 and c.get('publication.json')['revision']==revision)
if not c.get('approved-'+revision+'.json'):
    c.put('approved-'+revision+'.json',dict(job=id,revision=revision,approvedAt=now(),source='explicit owner instruction for this revision'),new=True)
c.publish(revision)
assert matches()==[c.state['post']]
print('CHECK published',c.state['post'],c.state['url'])
assert job()['yt_description'].count(c.state['url'])==1
print('CHECK social verified')
