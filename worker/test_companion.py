import unittest,json,os
from unittest.mock import patch,MagicMock
from types import SimpleNamespace
from worker import companion as c
from worker.release_policy import APPROVED,eligible
from worker import wp_blog_publisher as wp

class Bucket:
    def __init__(self): self.data={}
    def download(self,k):
        if k not in self.data:raise ValueError('not found')
        return self.data[k]
    def upload(self,k,v,file_options):
        if file_options['upsert']=='false' and k in self.data:raise ValueError('duplicate')
        self.data[k]=v

class Pipeline(unittest.TestCase):
    def setUp(self):
        self.bucket=Bucket()
        self.sb=MagicMock()
        self.sb.table().select().eq().single().execute().data=dict(storyboard_json={},yt_description="Watch")
        for path,val in [('worker.editorial_review.storage',self.bucket),('worker.companion.storage',self.bucket),('worker.article_budget.storage',self.bucket),('worker.config.get_supabase_admin',self.sb)]:
            p=patch(path,return_value=val);p.start();self.addCleanup(p.stop)
        p=patch.dict(os.environ,WP_USERNAME='test',WP_APP_PASSWORD='test',FETCHUP_SMART_AUTHORIZED='')
        p.start();self.addCleanup(p.stop)
        self.job=dict(id='test-id',raw_text='https://docs.example.org')
        self.pages=[]
        self.bad=False
        self.url=c.ROOT+'test-guide/'
        self.script='Use the logs.'
        self.draft=wp.TechArticleDraft(wp_title='Understand Kubernetes logs',wp_slug='test-guide',
            seo_description='Inspect previous logs',primary_keyword='Kubernetes',featured_image_alt='',
            wp_content='<div class="fetchup-article-container"><h2>Get logs</h2><p>Read the log. <a href="https://docs.example.org">Docs</a></p></div>')
        def get(url,headers=None):
            if 'categories?' in url:return SimpleNamespace(json=lambda:[{'id':4}])
            if 'posts?' in url:return SimpleNamespace(json=lambda:self.pages)
            if 'posts/' in url:return SimpleNamespace(json=lambda:self.pages[0])
            return SimpleNamespace(content=f'<link rel="canonical" href="{self.url}">'+('mismatch' if self.bad else self.pages[0]['content']['raw']))
        def post(url,json,**kw):
            if url.endswith('posts'):
                obj={key:{'raw':json[key]} for key in ('content','title','excerpt')}
                self.pages.append(dict(obj,slug=json['slug'],status='draft',id=2,link=self.url))
            else:self.pages[0]['status']=json['status']
            return SimpleNamespace(status_code=201,json=lambda:self.pages[0])
        self.http=patch('worker.companion.read',side_effect=get)
        self.send=patch('requests.post',side_effect=post)

    def prepare(self,mode='manual'):
        self.job['storyboard_json']={'meta':{'article_mode':mode}}
        p=c.Companion(self.sb,self.job)
        dossier=c.ResourceDossier(tool_name='Kubernetes',evidence_url='https://docs.example.org',raw_excerpt='Read the log.')
        with patch.object(c,'research',return_value=dossier),patch.object(c,'verify_link',side_effect=lambda u:u),patch.object(wp,'generate_fetchup_tech_guide',return_value=self.draft),patch.object(c,'assess',return_value=SimpleNamespace(extra_utility='Troubleshooting',warnings=[])):
            self.assertIn('Read the log.',p.begin('topic'))
            p.prepare(self.script)
            p.rendered(True)
        return p

    def publish(self,p):
        rev=p.state['revision']
        p.put('approved-'+rev+'.json',dict(job=p.id,revision=rev))
        with self.http,self.send,patch.object(c,'verify_link',side_effect=lambda u:u):
            p.publish(rev)

    def test_manual_readback_social_and_replay(self):
        p=self.prepare()
        self.assertFalse(self.pages)
        with self.assertRaises(RuntimeError):p.publish(p.state['revision'])
        self.publish(p);self.publish(p)
        self.assertEqual(p.state['url'],self.url)
        self.assertEqual(len(self.pages),1)
        update=self.sb.table().update.call_args.args[0]
        self.assertIn(self.url,update['yt_description'])
    def test_retry_content_verification(self):
        p=self.prepare();self.bad=True
        with self.assertRaises(RuntimeError):self.publish(p)
        self.assertNotIn('url',p.state)
        self.bad=False;self.publish(p)
        self.assertEqual(len(self.pages),1)
    def test_draft(self):
        p=self.prepare('draft_only')
        with self.assertRaises(RuntimeError):self.publish(p)
        self.assertFalse(self.pages)
    def test_auto_gate(self):
        p=self.prepare('smart_auto')
        self.job['created_at']='2026-12-20T00:00:00+00:00'
        self.bucket.data['policy/smart.json']=json.dumps(dict(enabled=True,post=2704,revision=APPROVED,validatedAt='2026-12-19T00:00:00+00:00')).encode()
        item=p.get('preview.json')
        self.assertFalse(c.allow_auto(item))
        with patch.dict(os.environ,FETCHUP_SMART_AUTHORIZED='owner-enabled'),self.http,self.send,patch.object(c,'verify_link',side_effect=lambda u:u):
            self.assertFalse(c.allow_auto(dict(item,warnings=['hold'])))
            p.publish(p.state['revision'],auto=True)
            self.assertEqual(p.state['url'],self.url)
    def test_disabled_and_legacy_auto(self):
        p=self.prepare('smart_auto')
        self.job['created_at']='2026-12-19T00:00:00+00:00'
        with patch.dict(os.environ,FETCHUP_SMART_AUTHORIZED='owner-enabled'):
            for flag,stamp in [(False,18),(True,20)]:
                self.bucket.data['policy/smart.json']=json.dumps(dict(enabled=flag,post=2704,revision=APPROVED,validatedAt=f'2026-12-{stamp}T00:00:00+00:00')).encode()
                with self.assertRaises(c.Hold):p.require_auto()
        self.assertFalse(self.pages)

    def test_critical(self):
        self.script='Gain 99% speed.'
        p=self.prepare()
        self.assertIsNone(p.state.get('revision'))
        self.assertEqual(p.state['validation'],'hold')
    def test_auth_and_retry(self):
        with patch.object(c.time,'sleep'),patch.object(c.requests,'get',side_effect=[SimpleNamespace(status_code=x) for x in (401,503,200)]) as request:
            with self.assertRaises(c.Hold):c.read(c.ROOT)
            self.assertEqual(c.read(c.ROOT).status_code,200)
            self.assertEqual(request.call_count,3)
    def test_unverified_links(self):
        self.assertNotIn('fetchup.xyz',c.description('Follow https://www.fetchup.xyz/guessed/'))

    def test_changed_revision(self):
        p=self.prepare()
        self.bucket.data[p.prefix+'preview.json']+=b' '
        with self.assertRaises(RuntimeError):self.publish(p)
        self.assertEqual(self.pages,[])

    def test_mismatched_url(self):
        p=self.prepare();self.url=c.ROOT+'another-page/'
        with self.assertRaises(RuntimeError):self.publish(p)
        self.assertNotIn('url',p.state)

    def test_concurrent_slug_reservation(self):
        p=self.prepare()
        key='slugs/'+c.digest(b'test-guide')+'.json'
        self.bucket.data[key]=b'{"job":"other"}'
        with self.assertRaises(RuntimeError):self.publish(p)
        self.assertFalse(self.pages)
        self.assertIsNone(p.get('publication.json'))

    def test_ambiguous_create(self):
        p=self.prepare()
        p.put('publication.json',dict(revision=p.state['revision']),new=True)
        with self.assertRaises(RuntimeError):self.publish(p)
        self.assertFalse(self.pages)

    def test_unverified_install_or_unsupported_version(self):
        self.draft.wp_content='<pre>pip install imaginary-package</pre>'
        with self.assertRaises(c.Hold):c.technical(self.draft,'',c.ResourceDossier(raw_excerpt='use Python'))

    def test_validated_release_only(self):
        policy=dict(enabled=True,post=2704,revision=APPROVED,validatedAt='2026-12-22T04:00:00Z')
        after='2026-12-22T04:00:01Z'
        self.assertTrue(eligible(policy,after,'smart_auto'))
        for mode in ('manual','draft_only'):
            self.assertFalse(eligible(policy,after,mode))
        for field in policy:
            self.assertFalse(eligible({**policy,field:None},after,'smart_auto'))
        self.assertFalse(eligible(policy,policy['validatedAt'],'smart_auto'))

    def test_observation(self):
        from publication.production_window import summarize
        job=dict(id="video",created_at="2026-12-22T05:00:00Z",status="awaiting_review")
        state=dict(startedAt=job["created_at"],events=[dict(state="video_rendered",at="2026-12-22T05:02:00Z")],article_publishing_attempts=2)
        row=summarize(job,state,dict(engaged_views=100,views=200))
        self.assertEqual(row['generation_seconds'],120)
        self.assertEqual(row['publication_retries'],1)
        self.assertIsNone(row['analytics']['viewed_vs_swiped'])
        self.assertIsNone(row['cost_usd'])
