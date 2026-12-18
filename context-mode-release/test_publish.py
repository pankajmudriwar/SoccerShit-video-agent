"""Offline tests only. No real network, credentials or publication."""
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch,Mock
import publish as p

VID='0123456789a'
class TestPublisher(unittest.TestCase):
    def setUp(self):
        self.log=[]
        self.handle='@OpenStackDaily'
        self.privacy='public'
        self.saved=False
        self.uploaded=False
        self.wp_ok=True
        self.status='processed'
        self.clash=False
        self.stack=[
            patch.dict(p.os.environ,{'SUPABASE_URL':'https://fixture.supabase.co',
                **{k:'test' for k in ['SUPABASE_SERVICE_ROLE_KEY','YOUTUBE_CLIENT_ID',
                'YOUTUBE_CLIENT_SECRET','WP_USERNAME','WP_APP_PASSWORD']}},clear=True),
            patch.object(p.requests,'request',side_effect=AssertionError('No real network in test')),
            patch.object(p,'call',side_effect=self.fake), patch.object(p.time,'sleep'),
            redirect_stdout(io.StringIO())]
        for item in self.stack:
            item.__enter__()
            self.addCleanup(item.__exit__,None,None,None)

    def fake(self,name,method,url,**opts):
        self.log.append(name)
        if name=='YouTube connection':return [{'channel_id':'owner','refresh_token':'test'}]
        if name=='YouTube OAuth refresh':return {'access_token':'test'}
        if name=='Channel lookup':return {'items':[{'id':'owner','snippet':{'customUrl':self.handle},'contentDetails':{'relatedPlaylists':{'uploads':'list'}}}]}
        if name=='Existing uploads':
            entry={'snippet':{'title':p.META['title'],'description':p.META['description'] if not self.clash else 'different','resourceId':{'videoId':VID}}}
            return {'items':[entry] if self.uploaded else []}
        if name=='FetchUp account':return {'capabilities':{'publish_posts':self.wp_ok}}
        if name=='Technology category':return [{'id':99}]
        if name=='Existing article':return [{'id':7,'status':'publish','content':{'raw':VID}}] if self.saved else []
        if name=='YouTube upload':
            self.assertEqual(method,'POST')
            self.assertTrue(p.VIDEO.read_bytes() in opts['data'])
            self.uploaded=True
            return {'id':VID}
        if name=='Video verification':
            return {'items':[{'snippet':{'channelId':'owner'},'status':{'privacyStatus':self.privacy,'uploadStatus':self.status}}]}
        if name=='FetchUp article':
            self.assertEqual(method,'POST')
            self.assertIn('https://www.youtube.com/shorts/'+VID,opts['json']['content'])
            self.assertNotIn('<!-- VIDEO -->',opts['json']['content'])
            self.assertEqual(opts['json']['status'],'publish')
            self.saved=True
            return {'id':7}
        if name=='Public article verification':
            self.assertNotIn('headers',opts)
            return {'status':'publish','content':{'rendered':VID},'link': 'https://www.fetchup.xyz/'+p.META['slug']+'/','slug':p.META['slug']}
        self.fail(name)
    def test_success_and_repeat(self):
        p.release()
        self.assertLess(self.log.index('Video verification'), self.log.index('FetchUp article'))
        p.release()
        for name in ('YouTube upload','FetchUp article'):
            self.assertEqual(self.log.count(name),1)
    def test_handle_mismatch(self):
        self.handle='Other'
        with self.assertRaises(p.Stop):p.release()
        self.assertFalse(self.uploaded or self.saved)
    def test_permissions(self):
        self.wp_ok=False
        with self.assertRaises(p.Stop):p.release()
        self.assertFalse(self.uploaded or self.saved)
    def test_private_upload_holds_article(self):
        self.privacy='private'
        with self.assertRaises(p.Stop):p.release()
        self.assertFalse(self.saved)
    def test_rejected_upload_holds_article(self):
        self.status='rejected'
        with self.assertRaises(p.Stop):p.release()
        self.assertFalse(self.saved)
    def test_duplicate_title(self):
        self.clash=self.uploaded=True
        with self.assertRaises(p.Stop):p.release()
        self.assertNotIn('YouTube upload',self.log)
        self.assertFalse(self.saved)
    def test_existing_blog_collision(self):
        self.saved=True
        with self.assertRaises(p.Stop):p.release()
        self.assertFalse(self.uploaded)
    def test_exact_file(self):
        p.offline()
        with patch.object(p,'SHA','bad'),self.assertRaises(p.Stop):p.offline()
    def test_size_limit(self):
        v=Mock()
        v.stat.return_value.st_size=50_000_000
        with patch.object(p,'VIDEO',v), self.assertRaises(p.Stop):p.offline()
if __name__=='__main__':unittest.main()
