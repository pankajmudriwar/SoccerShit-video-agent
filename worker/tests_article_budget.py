import json
import unittest
from datetime import datetime,timezone
from types import SimpleNamespace
from unittest.mock import patch,Mock
from worker import article_budget as b
from worker.article_worker import reject_title
from worker.companion import Hold

class Bucket:
    def __init__(self):self.data={}
    def download(self,k):
        if k not in self.data:raise ValueError("not found")
        return self.data[k]
    def upload(self,k,v,file_options):
        if file_options["upsert"]=="false" and k in self.data:raise ValueError("exists")
        self.data[k]=v
    def list(self,prefix,options):
        return [{"name":k[len(prefix)+1:]} for k in self.data if k.startswith(prefix+"/")]
    def remove(self,keys):
        for k in keys:self.data.pop(k,None)

class Budget(unittest.TestCase):
    def setUp(self):
        self.bucket=Bucket()
        b.save(self.bucket,b.POLICY,dict(enabled=True,enforce=True,category_id=9))
        for path,value in [("worker.article_budget.storage",self.bucket),("worker.config.get_supabase_admin",Mock())]:
            p=patch(path,return_value=value);p.start();self.addCleanup(p.stop)
    def post(self,i,status="publish",date="2026-12-31T05:00:00"):
        return dict(id=i,status=status,date_gmt=date,categories=[9])
    def test_ist_midnight(self):
        self.assertEqual(b.day("2026-12-30T18:30:00"),"2026-12-31")
        self.assertEqual(b.day("2026-12-30T18:29:59"),"2026-12-30")
    def test_daily_includes_scheduled_and_companion(self):
        with self.assertRaises(b.PublicationHold):
            b.enforce([self.post(1),self.post(2,"future")],{"category_id":9},datetime(2026,12,31,tzinfo=timezone.utc))
    def test_target_and_duplicates(self):
        posts=[self.post(i,date="2026-12-01T00:00:00") for i in range(50)]
        with self.assertRaises(b.PublicationHold):b.enforce(posts,{"category_id":9})
        self.assertEqual(b.counts(posts+posts,9)[0],50)
    def test_backdated_publications_counted(self):
        for i in (3,4):b.save(self.bucket,"articles/receipts/"+str(i)+".json",{"post_id":i,"at":datetime.now(timezone.utc).isoformat()})
        with patch.object(b,"inventory",return_value=[]):
            f=Mock()
            with self.assertRaises(b.PublicationHold):b.guarded_post("https://www.fetchup.xyz/wp-json/wp/v2/posts/2",{"status":"publish"},{},f)
            f.assert_not_called()
    def test_private_not_counted(self):
        self.assertEqual(b.counts([self.post(1,"draft"),self.post(2,"private")],9)[0],0)
    def test_lock_blocks_parallel(self):
        b.save(self.bucket,b.LOCK,{"token":"other"},new=True)
        f=Mock()
        with self.assertRaises(b.PublicationHold):b.guarded_post("https://www.fetchup.xyz/wp-json/wp/v2/posts/2",{"status":"publish"},{},f)
        f.assert_not_called()
    def test_ambiguous_failure_retains_lock(self):
        with patch.object(b,"inventory",return_value=[]):
            with self.assertRaises(TimeoutError):b.guarded_post("https://www.fetchup.xyz/wp-json/wp/v2/posts/2",{"status":"publish"},{},Mock(side_effect=TimeoutError))
        self.assertIsNotNone(b.load(self.bucket,b.LOCK))
    def test_success_receipt_and_unlock(self):
        response=SimpleNamespace(status_code=200,json=lambda:dict(id=2,status="publish",link="https://www.fetchup.xyz/a/"))
        with patch.object(b,"inventory",return_value=[]):
            b.guarded_post("https://www.fetchup.xyz/wp-json/wp/v2/posts/2",{"status":"publish"},{},lambda:response)
        self.assertIsNone(b.load(self.bucket,b.LOCK))
        self.assertEqual(b.load(self.bucket,"articles/receipts/2.json")["post_id"],2)
    def test_disable_fails_closed(self):
        b.save(self.bucket,b.POLICY,dict(enabled=False,enforce=True,category_id=9))
        f=Mock()
        with self.assertRaises(b.PublicationHold):b.guarded_post("x",{"status":"publish"},{},f)
        f.assert_not_called()
    def test_draft_unchanged(self):
        f=Mock(return_value="draft")
        self.assertEqual(b.guarded_post("x",{"status":"draft"},{},f),"draft")
    def test_existing_publish_update(self):
        with patch.object(b,"inventory",return_value=[self.post(2)]):
            f=Mock(return_value="existing")
            self.assertEqual(b.guarded_post("https://www.fetchup.xyz/wp-json/wp/v2/posts/2",{"status":"publish"},{},f),"existing")
    def test_bad_title_and_duplicate(self):
        for title,posts in [("The Ultimate Guide to Linux",[]),("Why git stash leaves new files behind",[{"title":"Why git stash leaves new files behind"}])]:
            with self.assertRaises(Hold):reject_title(title,posts)
    def test_reserve_target_for_scheduled(self):
        posts=[self.post(i,date="2026-12-01T00:00:00") for i in range(49)]+[self.post(51,"future","2027-01-01T00:00:00")]
        with self.assertRaises(b.PublicationHold):b.enforce(posts,{"category_id":9})
if __name__=="__main__":unittest.main()
