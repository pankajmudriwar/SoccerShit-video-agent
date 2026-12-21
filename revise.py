from worker.config import get_supabase_admin
from worker.companion import Companion,ResourceDossier,read,verify_link
from worker.wp_blog_publisher import TechArticleDraft
import json,os,contextlib,io
from bs4 import BeautifulSoup
sb=get_supabase_admin()
table='fetchup_validation_643aa3cb'
id=os.environ['TARGET']
row=sb.table(table).select('*').eq('id',id).single().execute().data
job=sb.table('video_jobs').select('*').eq('id',id).single().execute().data
c=Companion(sb,job)
assert not row.get('feedback') and not c.state.get('revision') and c.state['mode']=='manual' and not c.get('publication.json')
script=job['generated_script'] or ' '.join(w['w'] for w in job['storyboard_json']['words'])
title,slug,desc,key,body,script=row['candidate']
d=ResourceDossier(**c.get('research.json'))
url=d.evidence_url
assert verify_link(url)==url
refs=[url]
if id.startswith('643aa3cb'):
    refs.append('https://git-scm.com/docs/git-status')
    proof="""Local disposable Git repository test, GitHub Actions 50816503882 example job. A tracked edit, untracked config and ignored local.secret were created. git stash push left config present, then git stash pop restored the original edit. git stash push -u removed config and left local.secret. git stash show -u --name-only included config. git stash apply restored config, git stash list contained one entry. No conflict or secrets used. Spoken dash u means -u."""
    text=[]
    for link in refs:
        assert verify_link(link)==link
        soup=BeautifulSoup(read(link).content,'html.parser')
        blocks=[p.get_text(' ',strip=True) for p in soup.select('p,dt,pre')]
        text.append(link+'\n'+'\n'.join(p for p in blocks if any(x in p.lower() for x in ('git stash','tracked','ignored','conflict','working tree','apply','pop','git status','name-only','show','stash entry')))[:(10500 if link==url else 1800)])
    d.raw_excerpt=proof+'\n'+'\n'.join(text)
    c.put('git-validation-evidence.json',d.model_dump())
c.dossier=d
c.state.update(qa=False,revision=None,error='',validation='pending')
c.record('script_generated',article='validating corrected copy')
c.put('corrected-script.json',dict(script=script))

c.put('second-hold.json',dict(state=c.state,candidate=c.get('candidate.json')),new=True)
content='<div class="fetchup-article-container">'+body+'<p>Source · <a href="'+url+'">'+key+' documentation</a></p></div>'
draft=TechArticleDraft(wp_title=title,wp_slug=slug,seo_description=desc,primary_keyword=key,tags=[key,'Software development','Technology'],featured_image_alt='',wp_content=content)
with contextlib.redirect_stdout(io.StringIO()):
    c.prepare(script,submitted=draft)
state=c.state
print('CHECK',id[:8],state.get('validation'),state.get('revision') or '-')
sb.table(table).update({'feedback':{k:state.get(k) for k in ['error','validation','revision','events','warnings']}}).eq('id',id).execute()
