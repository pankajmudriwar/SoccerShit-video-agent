import unittest
from unittest.mock import patch
from worker.longform_semantic import Visual, validate, review_story, Review, Finding
from worker.longform_director import pronunciation


class Contract(unittest.TestCase):
    def setUp(self):
        self.source="Rust, Python, API, MCP, Cache, Memory and Journal"
        self.s=dict(spoken_text="Read the journal")
        self.v=Visual(kind="architecture",basis="source",quote=self.source,
                      concept="Runtime",objective="Explain the flow",
                      rows=[dict(label="API",detail="Read an entry"),dict(label="Journal",detail="Store events")])

    def test_labels(self):
        for label in self.source.replace(" and ",", ").split(", ")[:-1]:
            self.v.rows[0].label=label
            validate(self.v,self.s,self.source)
        for label in ("without","the","Lorem ipsum","Mem…","Journal","Imaginary"):
            self.v.rows[0].label=label
            with self.assertRaises(ValueError):
                validate(self.v,self.s,self.source)

    def test_code_and_claims(self):
        self.v.kind="code"
        self.v.rows[0].label="Interface"
        self.v.rows[1].label="Storage"
        self.v.rows[0].detail="API"
        self.v.rows[1].detail="Journal"
        validate(self.v,self.s,self.source)
        self.v.rows[1].detail="PASS"
        with self.assertRaises(ValueError):
            validate(self.v,self.s,self.source)
        self.v.kind="metric"
        self.v.rows[0].detail="2 GB"
        with self.assertRaises(ValueError):
            validate(self.v,self.s,self.source)

    def test_editor(self):
        self.assertEqual(pronunciation("4.1 MiB"),"4.1 mebibytes")
        with patch("worker.longform_director._call_llm_with_retry",return_value=Review(issues=[Finding(beat=0,problem="unsupported")])):
            with self.assertRaisesRegex(ValueError,"unsupported"):
                review_story(dict(chapters=[dict(beats=[self.s])]),self.source)
