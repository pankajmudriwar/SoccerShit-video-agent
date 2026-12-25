import unittest
from unittest.mock import patch
from worker.longform_semantic import (
    Visual, validate, review_story, Review, Finding, LooseBatch, LooseVisual,
    fallback_visual, normalize_visual, plan, shorten_prose,
)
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

    def _scene(self, spoken, archetype="mechanism_flow"):
        return dict(spoken_text=spoken, archetype=archetype, micro_beats=[{}, {}, {}])

    def _loose(self, **kwargs):
        rows = kwargs.pop("rows")
        payload = dict(
            concept=kwargs.get("concept", "Runtime flow"),
            objective=kwargs.get("objective", "Explain the source flow"),
            kind=kwargs.get("kind", "process"),
            basis=kwargs.get("basis", "illustration"),
            quote=kwargs.get("quote", ""),
            rows=rows,
        )
        return LooseVisual(**payload)

    def test_overlong_label_and_detail_are_accepted_then_shortened(self):
        scene = self._scene("The journal stores events after the API reads an entry.")
        raw = self._loose(
            concept="Runtime journal flow for stored events",
            objective="Explain how the journal stores events after a read",
            rows=[
                dict(label="API read request path", detail="The API reads an entry from the journal store"),
                dict(label="Journal", detail="Store events"),
            ],
        )
        visual = normalize_visual(raw, scene, self.source)
        self.assertLessEqual(len(visual.rows[0].label), 24)
        self.assertLessEqual(len(visual.rows[0].detail), 42)
        self.assertNotIn("…", visual.rows[0].label + visual.rows[0].detail)
        self.assertFalse(visual.rows[0].detail.endswith(("the", "not", "42")))
        validate(visual, scene, self.source)

    def test_shorten_keeps_negation_and_units(self):
        self.assertEqual(shorten_prose("Files do not survive the upgrade", 18), "")
        self.assertEqual(shorten_prose("Files do not survive the upgrade", 24), "Files do not survive")
        self.assertEqual(shorten_prose("Latency stays at 14 ms after warmup", 22), "Latency stays at 14 ms")
        self.assertEqual(shorten_prose("Backup when the disk is quiet", 12), "Backup")

    def test_mixed_batch_keeps_valid_visuals_and_retries_only_bad_ones(self):
        scenes = [
            self._scene("Read the journal after the API stores an entry."),
            self._scene("Cache memory keeps the journal nearby for later reads."),
        ]
        calls = []

        def fake_llm(system, user, schema, attempts=2):
            calls.append(user)
            if len(calls) == 1:
                return LooseBatch(visuals=[
                    self._loose(rows=[dict(label="API", detail="Read an entry"), dict(label="Journal", detail="Store events")]),
                    self._loose(rows=[
                        dict(label="Cache", detail="Keep journal"),
                        dict(label="Cache", detail="Keep journal"),
                    ]),
                ])
            return LooseBatch(visuals=[
                self._loose(rows=[dict(label="Cache", detail="Keep journal nearby"), dict(label="Memory", detail="Later reads")]),
            ])

        props = {"scenes": scenes}
        with patch("worker.longform_director._call_llm_with_retry", side_effect=fake_llm):
            plan(props, self.source)
        self.assertEqual(len(calls), 2)
        self.assertIn("Cache memory", calls[1])
        self.assertNotIn("Read the journal", calls[1])
        self.assertEqual(scenes[0]["visual"]["rows"][0]["label"], "API")
        self.assertEqual(scenes[1]["visual"]["rows"][0]["label"], "Cache")
        self.assertFalse(scenes[0].get("visual_fallback"))

    def test_literal_command_that_cannot_fit_uses_fallback(self):
        command = "docker compose -f immich/docker-compose.yml up -d --remove-orphans"
        source = f"Run {command} after the upgrade finishes."
        scene = self._scene("Run the compose command after the upgrade finishes.")
        raw = self._loose(
            kind="terminal",
            basis="source",
            quote=source,
            concept="Compose restart",
            objective="Show the literal restart command",
            rows=[dict(label="Command", detail=command), dict(label="When", detail="after the upgrade finishes")],
        )
        with self.assertRaisesRegex(ValueError, "literal excerpt cannot fit"):
            normalize_visual(raw, scene, source)
        visual = fallback_visual(scene, source)
        blob = " ".join(row.detail for row in visual.rows)
        self.assertNotIn("docker compose", blob)
        self.assertNotRegex(blob, r"\d")
        validate(visual, scene, source)

    def test_all_models_unavailable_fails_when_too_many_fallbacks(self):
        scenes = [self._scene("Journal stores events after the API read completes.") for _ in range(16)]
        props = {"scenes": scenes}
        with patch("worker.longform_director._call_llm_with_retry", side_effect=RuntimeError("all models failed")):
            with self.assertRaisesRegex(ValueError, "Too many scenes needed a fallback visual"):
                plan(props, self.source)

    def test_prompt_states_character_limits(self):
        from worker.longform_semantic import VISUAL_PLAN_PROMPT
        self.assertIn("row label 1-24", VISUAL_PLAN_PROMPT)
        self.assertIn("row detail 1-42", VISUAL_PLAN_PROMPT)
        self.assertIn("concept 3-46", VISUAL_PLAN_PROMPT)
        self.assertIn("objective 8-120", VISUAL_PLAN_PROMPT)
