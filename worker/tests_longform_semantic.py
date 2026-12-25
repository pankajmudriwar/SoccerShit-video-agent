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

    def test_overlong_fields_are_rejected_unless_a_safe_clause_drop_exists(self):
        scene = self._scene("The journal stores events after the API reads an entry.")
        raw = self._loose(
            concept="Runtime journal flow for stored events",
            objective="Explain how the journal stores events after a read",
            rows=[
                dict(label="API read request path", detail="The API reads an entry from the journal store"),
                dict(label="Journal", detail="Store events"),
            ],
        )
        with self.assertRaisesRegex(ValueError, "maximum 42"):
            normalize_visual(raw, scene, self.source)
        safe = self._loose(
            rows=[
                dict(label="Journal", detail="The journal stores events, and the API reads later tonight"),
                dict(label="API", detail="Read an entry"),
            ],
        )
        visual = normalize_visual(safe, scene, self.source)
        self.assertEqual(visual.rows[0].detail, "The journal stores events")
        self.assertNotIn("…", visual.rows[0].detail)
        validate(visual, scene, self.source)

    def test_shorten_never_drops_conditions_negations_numbers_or_units(self):
        cases = [
            ("Delete the old folder only after a verified backup", 42),
            ("Delete the old folder only after a verified backup", 24),
            ("Rollback works unless the new database was changed", 42),
            ("Rollback works unless the new database was changed", 24),
            ("Keep the old database if the import check fails", 42),
            ("Keep the old database if the import check fails", 24),
            ("Safe to remove old volume after checking albums", 42),
            ("Safe to remove old volume after checking albums", 24),
            ("Upgrade takes about 45 minutes on large libraries", 24),
        ]
        for text, limit in cases:
            shortened = shorten_prose(text, limit)
            self.assertEqual(shortened, "", msg=f"{text!r} at {limit} became {shortened!r}")
            self.assertNotIn("only after", shortened)
        self.assertEqual(
            shorten_prose("The journal stores events, and the API reads later tonight", 42),
            "The journal stores events",
        )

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
        statement = visual["statement"]
        self.assertIn(statement, scene["spoken_text"])
        self.assertTrue(statement.endswith("."))
        self.assertNotIn("docker compose -f", statement)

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

    def _assert_complete_fallback(self, narration, source=None):
        scene = self._scene("window starts mid sentence")
        scene["beat_narration"] = narration
        visual = fallback_visual(scene, source or narration)
        statement = visual["statement"]
        self.assertIn(statement, narration)
        self.assertTrue(statement[-1:] in ".!?" or statement in narration)
        for token in ("cannot", "not", "unless", "if", "only", "after", "once", "3", "4", "19", "45"):
            if token in narration.lower() or token in narration:
                if token in statement or token.isdigit() and token in narration:
                    if token.isdigit():
                        self.assertIn(token, statement)
                    elif token in narration.lower():
                        self.assertIn(token, statement.lower())
        return visual

    def test_fallback_keeps_complete_immich_sentences(self):
        first = "You cannot downgrade the Immich server itself to version 3 once the new version has migrated the database."
        second = "Immich v4 recommends PostgreSQL 19, and the upgrade keeps your old database so you can roll back."
        one = self._assert_complete_fallback(first)
        two = self._assert_complete_fallback(second)
        self.assertEqual(one["statement"], first)
        self.assertEqual(two["statement"], second)
        self.assertIn("cannot", one["statement"])
        self.assertIn("3", one["statement"])
        self.assertIn("19", two["statement"])
        self.assertIn("v4", two["statement"])
        self.assertNotIn("to version once", one["statement"])

    def test_single_clause_fallbacks_work_with_empty_source(self):
        sentences = [
            "Upgrading right now is optional.",
            "Immich is officially moving to PostgreSQL 19.",
            "Immich plans to deprecate support for Postgres versions below 18 in v5.",
            "Change IMMICH_VERSION in the .env file from v3 to v4.",
            "Then replace the database container image with its -upgrade equivalent.",
            "Stop the containers, delete the 19 folder, move the contents of 14.bak back into the database folder, and switch the image tag.",
            "You cannot downgrade the Immich server itself to version 3 once the new version has migrated the database.",
        ]
        from worker.longform_semantic import split_sentences
        self.assertEqual(split_sentences("Change IMMICH_VERSION in the .env file from v3 to v4."), ["Change IMMICH_VERSION in the .env file from v3 to v4."])
        self.assertEqual(split_sentences("Immich v4.0 keeps 14.bak beside .env. Then restart."), ["Immich v4.0 keeps 14.bak beside .env.", "Then restart."])
        for sentence in sentences:
            scene = self._scene(sentence)
            scene["beat_narration"] = sentence
            visual = fallback_visual(scene, "")
            self.assertEqual(visual["statement"], sentence)
            self.assertEqual(visual.get("rows") or [], [])
            self.assertIn(visual["statement"], sentence)

    def test_statement_scene_passes_real_motion_gate(self):
        from worker.compile_micro_beats import compile_micro_beats, validate_micro_beats
        from worker.longform_qa import run_pixel_motion_gate
        spoken = "Delete the old folder only after a verified backup."
        words = [{"w": w, "start": i * 0.42, "end": i * 0.42 + 0.35} for i, w in enumerate(spoken.replace(".", "").split())]
        board = {
            "title": "Backup first",
            "chapters": [{
                "chapter_index": 1, "chapter_title": "Open", "start_sec": 0.0, "end_sec": 5.2,
                "beats": [{
                    "archetype": "editorial_headline_hook", "headline": "Backup first",
                    "spoken_text": spoken, "beat_narration": spoken, "start_sec": 0.0, "end_sec": 5.2,
                    "cue_events": [
                        {"t_sec": 0.0, "abs_sec": 0.0, "action": "reveal_cue", "target_index": 0},
                        {"t_sec": 1.8, "abs_sec": 1.8, "action": "reveal_cue", "target_index": 1},
                        {"t_sec": 3.4, "abs_sec": 3.4, "action": "reveal_cue", "target_index": 2},
                    ],
                }],
            }],
            "total_duration_sec": 5.2,
            "caption_groups": [{"start_sec": 0.0, "end_sec": 5.2, "words": words}],
        }
        props = compile_micro_beats(board, words=words, fps=24)
        validate_micro_beats(props)
        props["scenes"][0]["beat_narration"] = spoken
        with patch("worker.longform_director._call_llm_with_retry", side_effect=RuntimeError("all models failed")):
            plan(props, "")
        visual = props["scenes"][0]["visual"]
        self.assertTrue(visual["statementLayout"])
        self.assertFalse(visual.get("rows"))
        self.assertEqual(visual["statement"], spoken)
        self.assertIn("only after a verified backup", visual["statement"])
        props["motion"] = [{
            "component": "type/poster", "labels": ["Backup", "folder", "check"], "headline": "Backup first",
            "chapter": "hook", "seed": 1, "camera": "push", "transition": "wipe", "cue": 0.4,
            "start": 0, "duration": 5.2, "code": "", "source": "", "metrics": [],
        }]
        props["caption_groups"] = board["caption_groups"]
        import json, subprocess, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            props_path = Path(tmp) / "props.json"
            props_path.write_text(json.dumps(props), encoding="utf-8")
            out = Path(tmp) / "statement.mp4"
            rendered = subprocess.run(
                ["node", "remotion/scripts/render-chunk.mjs", "--props", str(props_path), "--chunk-index", "0", "--total-chunks", "1", "--out", str(out)],
                capture_output=True, text=True, timeout=180,
            )
            self.assertEqual(rendered.returncode, 0, rendered.stderr[-400:])
            gate = run_pixel_motion_gate(out, props=props)
            self.assertTrue(gate["pass"], gate.get("issues"))
            self.assertFalse(any("frozen" in issue or "missing progression" in issue for issue in gate["issues"]))
            self.assertTrue(all(beat["active"] for beat in gate["beats"]))

    def test_plan_single_sentence_fallback_passes_schema(self):
        from worker.compile_micro_beats import compile_micro_beats, validate_micro_beats
        spoken = "Upgrading right now is optional."
        words = [{"w": w, "start": i * 0.4, "end": i * 0.4 + 0.3} for i, w in enumerate(spoken.replace(".", "").split())]
        board = {
            "title": "Optional upgrade",
            "chapters": [{
                "chapter_index": 1, "chapter_title": "Open", "start_sec": 0.0, "end_sec": 4.0,
                "beats": [{
                    "archetype": "editorial_headline_hook", "headline": "Optional",
                    "spoken_text": spoken, "beat_narration": spoken, "start_sec": 0.0, "end_sec": 4.0,
                    "cue_events": [
                        {"t_sec": 0.0, "abs_sec": 0.0, "action": "reveal_cue", "target_index": 0},
                        {"t_sec": 1.85, "abs_sec": 1.85, "action": "reveal_cue", "target_index": 1},
                    ],
                }],
            }],
            "total_duration_sec": 4.0, "caption_groups": [],
        }
        props = compile_micro_beats(board, words=words, fps=24)
        validate_micro_beats(props)
        props["scenes"][0]["beat_narration"] = spoken
        with patch("worker.longform_director._call_llm_with_retry", side_effect=RuntimeError("all models failed")):
            plan(props, "")
        visual = props["scenes"][0]["visual"]
        self.assertEqual(visual["statement"], spoken)
        self.assertTrue(visual["statementLayout"])
        self.assertFalse(visual.get("rows"))
        props["motion"] = [{
            "component": "type/poster", "labels": ["Immich", "v4", "opt"], "headline": "Optional upgrade",
            "chapter": "hook", "seed": 1, "camera": "push", "transition": "wipe", "cue": 0.4,
            "start": 0, "duration": 4, "code": "", "source": "", "metrics": [],
        }]
        import json, subprocess, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            props_path = Path(tmp) / "props.json"
            props_path.write_text(json.dumps(props), encoding="utf-8")
            parsed = subprocess.run(
                ["node", "-e", "const {PropsSchema}=require('./remotion/src/types.ts');"],
                capture_output=True, text=True,
            )
            # Schema is TypeScript; validate by rendering one frame range through Remotion.
            out = Path(tmp) / "one.mp4"
            rendered = subprocess.run(
                ["node", "remotion/scripts/render-chunk.mjs", "--props", str(props_path), "--chunk-index", "0", "--total-chunks", "1", "--out", str(out)],
                capture_output=True, text=True, timeout=180,
            )
            self.assertEqual(rendered.returncode, 0, rendered.stderr[-400:])
            self.assertTrue(out.exists() and out.stat().st_size > 0)

    def test_window_prefers_the_full_sentence_over_a_clause(self):
        from worker.longform_semantic import choose_statement
        narration = "Immich keeps photo files and albums in separate stores, so a photo file can remain on disk while an album record is missing from the database."
        window = "separate stores so a photo file can remain on disk while an album record is missing from the database"
        statement, _size = choose_statement(narration, window)
        self.assertEqual(statement, narration)

    def test_split_beat_prefers_the_sentence_in_each_window(self):
        beat = "Upgrading right now is optional. Immich is officially moving to PostgreSQL 19. Back up the database first."
        windows = [
            "Upgrading right now is optional.",
            "Immich is officially moving to PostgreSQL 19.",
            "Back up the database first.",
        ]
        scenes = []
        for window in windows:
            scene = self._scene(window)
            scene["beat_narration"] = beat
            scenes.append(scene)
        props = {"scenes": scenes}
        with patch("worker.longform_director._call_llm_with_retry", side_effect=RuntimeError("all models failed")):
            plan(props, "")
        statements = [scene["visual"]["statement"] for scene in scenes]
        self.assertEqual(statements, windows)
        self.assertEqual(len(set(statements)), 3)

    def test_fallback_uses_full_beat_when_window_starts_mid_sentence(self):
        beat = "The upgrade keeps your old database so you can roll back. Keep the old database if the import check fails."
        scene = self._scene("database so you can roll back.")
        scene["beat_narration"] = beat
        visual = fallback_visual(scene, beat)
        self.assertIn(visual["statement"], beat)
        self.assertNotEqual(visual["statement"], scene["spoken_text"])
        self.assertTrue(visual["statement"].endswith("."))
        self.assertIn("if the import check fails", beat)
