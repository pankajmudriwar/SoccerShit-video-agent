import json
import unittest
from unittest.mock import Mock
from worker.prepare_existing import eligible, digest


class ReleaseTests(unittest.TestCase):
    def test_require_exact_decision_and_live_original(self):
        raw = b'{"post":2680,"url":"https://www.fetchup.xyz/test/"}'
        revision = digest(raw)
        live = dict(id=2680,link=json.loads(raw)["url"],status="publish",
                    content={"raw":"prior"},modified_gmt="date")
        decision = dict(post=2680,action="approve",revision=revision,originalHash=digest(b"prior"))
        def check(action="approve", rev=revision, original="prior"):
            bucket = Mock()
            bucket.download.side_effect = [raw,json.dumps(dict(decision,action=action))]
            return eligible(bucket,"wp-2680",rev,dict(live,content={"raw":original}))
        self.assertEqual(check()["approval"], decision)
        for bad in (dict(action="reject"),dict(action="review-only"),dict(rev="0"*64),dict(original="changed")):
            with self.assertRaises(ValueError):
                check(**bad)
