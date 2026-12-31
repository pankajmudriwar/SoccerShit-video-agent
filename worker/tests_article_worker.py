import unittest
from unittest.mock import patch,Mock
from types import SimpleNamespace
from worker.article_worker import Article,Originality,editorial_originality,Hold
from worker import article_budget as b
from worker.tests_article_budget import Bucket

class ArticleSafeguards(unittest.TestCase):
    def test_no_video_job_created(self):
        bucket=Bucket();sb=Mock()
        with patch("worker.article_worker.storage",return_value=bucket):
            a=Article(sb,"2026-12-31-08",dict(title="Git file links",reader_problem="Share stable lines",source_url="https://docs.github.com"))
        sb.table.assert_not_called()
        self.assertEqual(a.prefix,a.id+"/")
        self.assertEqual(a.state["mode"],"smart_auto")
    def test_critical_originality_hold(self):
        for override in [dict(overlapping_ids=["1"]),dict(useful_beyond_sources=False),dict(unsupported_claims=["claim"]),dict(warnings=["unverified"])]:
            values=dict(overlapping_ids=[],useful_beyond_sources=True,original_contribution="Practical decision procedure",unsupported_claims=[],warnings=[])
            with patch("worker.article_worker.call_with_fallback",return_value=Originality(**{**values,**override})):
                with self.assertRaises(Hold):editorial_originality({},SimpleNamespace(raw_excerpt="source"),[])
    def test_no_manual_required_publication(self):
        bucket=Bucket()
        with patch("worker.article_worker.storage",return_value=bucket):
            a=Article(Mock(),"slot",dict(title="Git",reader_problem="Git",source_url="https://docs.github.com"))
        b.save(bucket,b.POLICY,dict(enabled=True,enforce=True))
        a.state["validation"]="passed"
        b.save(bucket,a.prefix+"preview.json",dict(validated=True,manual_required=True))
        with self.assertRaises(Hold):a.publish_article([])
    def test_shutdown_and_warning(self):
        bucket=Bucket()
        with patch("worker.article_worker.storage",return_value=bucket):
            a=Article(Mock(),"slot",dict(title="Git",reader_problem="Git",source_url="https://docs.github.com"))
        for policy in ({},{"enabled":False,"enforce":True},{"enabled":True,"enforce":False}):
            b.save(bucket,b.POLICY,policy)
            with self.assertRaises(Hold):a.require_auto()
        b.save(bucket,b.POLICY,{"enabled":True,"enforce":True})
        a.state.update(validation="passed",warnings=["unverified"])
        with self.assertRaises(Hold):a.require_auto()
if __name__=="__main__":unittest.main()
