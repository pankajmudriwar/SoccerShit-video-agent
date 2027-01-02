"""Unit tests for Track C: Priority 4 (Animation Diversity) & Priority 5 (Shared Verified Evidence)."""

from __future__ import annotations

import json
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent


def _import_longform_director():
    injected = False
    had_director = "worker.director_agent" in sys.modules
    had_bare = "director_agent" in sys.modules
    if not had_director:
        try:
            import worker.director_agent  # noqa: F401
        except ModuleNotFoundError:
            stub = types.ModuleType("worker.director_agent")
            stub.extract_word_timestamps = lambda *args, **kwargs: {"words": [], "duration": 0.0}  # type: ignore[attr-defined]
            stub.synthesize_and_clean_audio = lambda *args, **kwargs: None  # type: ignore[attr-defined]
            sys.modules["worker.director_agent"] = stub
            if not had_bare:
                sys.modules["director_agent"] = stub
            injected = True
    try:
        from worker import longform_director as _ld
        return _ld
    finally:
        if injected:
            sys.modules.pop("worker.director_agent", None)
            if not had_bare:
                sys.modules.pop("director_agent", None)


class _FakeQuery:
    def __init__(self, rows):
        self._rows = list(rows)

    def select(self, *_args, **_kwargs):
        return self

    def neq(self, col, val):
        self._rows = [r for r in self._rows if r.get(col) != val]
        return self

    def in_(self, col, vals):
        allowed = set(vals)
        self._rows = [r for r in self._rows if r.get(col) in allowed]
        return self

    def eq(self, col, val):
        self._rows = [r for r in self._rows if r.get(col) == val]
        return self

    def order(self, *_args, **_kwargs):
        return self

    def limit(self, n):
        self._rows = self._rows[:n]
        return self

    def execute(self):
        return types.SimpleNamespace(data=list(self._rows))


class _FakeSupabase:
    def __init__(self, rows):
        self._rows = rows

    def table(self, _name):
        return _FakeQuery(self._rows)


class TestVerifiedEvidenceBundle(unittest.TestCase):
    def test_extraction_decoupled_ignores_google_news_and_preserves_past_3800(self) -> None:
        from worker.verified_evidence import (
            build_verified_evidence_bundle,
            load_evidence_bundle,
            save_evidence_bundle,
        )

        filler = "Detailed technical background on local model serving and memory sizing. " * 70
        self.assertGreater(len(filler), 4200)
        source_text = (
            filler
            + "\n< 24 GiB VRAM: 4k context, 24-48 GiB VRAM: 32k context, >= 48 GiB VRAM: 256k context.\n"
            + "```bash\n"
            + "OLLAMA_CONTEXT_LENGTH=32768 ollama serve\n"
            + "server ready on 11434\n"
            + "```\n"
            + "- OLLAMA_CONTEXT_LENGTH=4096\n"
            + "+ OLLAMA_CONTEXT_LENGTH=32768\n"
            + "Check worker/longform_director.py and remotion/src/types.ts.\n"
        )

        bundle_bad_exc = build_verified_evidence_bundle(
            source_text=source_text,
            research_data={"raw_excerpt": "Google News", "evidence_url": "https://ollama.com/docs/context"},
        )
        combined = bundle_bad_exc.combined_source_text()
        self.assertNotIn("Google News", combined)
        self.assertIn("256k context", combined)
        self.assertIn("OLLAMA_CONTEXT_LENGTH=32768 ollama serve", combined)
        self.assertTrue(any("ollama serve" in c.command for c in bundle_bad_exc.verified_commands))
        self.assertTrue(any(c.output == "server ready on 11434" for c in bundle_bad_exc.verified_commands))
        self.assertTrue(bundle_bad_exc.verified_diffs)
        self.assertIn("worker/longform_director.py", bundle_bad_exc.verified_tree_items)
        self.assertTrue(any(m.value == 256.0 and m.unit == "k" and "48" in m.condition for m in bundle_bad_exc.verified_metrics))

        # Short (<120 chars) research excerpt must be ignored
        bundle_short = build_verified_evidence_bundle(
            source_text=source_text,
            research_data={"raw_excerpt": "Short blurb only."},
        )
        self.assertNotIn("Short blurb only.", bundle_short.combined_source_text())

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "evidence.json"
            save_evidence_bundle(bundle_bad_exc, p)
            loaded = load_evidence_bundle(p)
            self.assertEqual(loaded.source_sha256, bundle_bad_exc.source_sha256)
            self.assertEqual(loaded.combined_source_text(), combined)

    def test_validate_visual_matches_evidence_rejects_bad_and_accepts_grounded(self) -> None:
        from worker.verified_evidence import build_verified_evidence_bundle, validate_visual_matches_evidence

        source = (
            "Ollama defaults by GPU memory:\n"
            "< 24 GiB VRAM: 4k context, 24-48 GiB VRAM: 32k context, >= 48 GiB VRAM: 256k context.\n"
            "Run:\n```bash\nOLLAMA_CONTEXT_LENGTH=32768 ollama serve\n```\n"
            "Measured latency is 45 ms after warm cache.\n"
        )
        bundle = build_verified_evidence_bundle(source, primary_url="https://ollama.com/docs/context")

        # Valid grounded scene passes
        good_scene = {
            "archetype": "clash_scorecard",
            "headline": "Default Context Limits by VRAM",
            "left_title": "< 24 GiB VRAM",
            "right_title": ">= 48 GiB VRAM",
            "rows": [
                {"label": "Context Limit", "left_val": "4k", "right_val": "256k"},
            ],
            "code": "OLLAMA_CONTEXT_LENGTH=32768 ollama serve",
            "visual": {
                "kind": "metric",
                "concept": "Context Default Tiers",
                "rows": [
                    {"label": ">= 48 GiB VRAM", "detail": "256k context"},
                    {"label": "< 24 GiB VRAM", "detail": "4k context"},
                ],
            },
        }
        self.assertEqual(validate_visual_matches_evidence(good_scene, bundle), [])

        # Unitless numeric words & bare 'tokens' rejected
        bad_words = {
            "archetype": "mechanism_flow",
            "headline": "Memory Tiers",
            "visual": {
                "kind": "metric",
                "concept": "Memory Tiers",
                "rows": [
                    {"label": "forty-eight", "detail": "two-hundred-fifty-six"},
                    {"label": "tokens", "detail": "sixty-four"},
                ],
            },
        }
        issues_words = validate_visual_matches_evidence(bad_words, bundle)
        self.assertTrue(any("unitless_numeric_word_label" in i for i in issues_words), issues_words)
        self.assertTrue(any("unitless_bare_label" in i for i in issues_words), issues_words)

        # Fake code absent from bundle rejected
        bad_code = {
            "archetype": "live_code_tdd",
            "headline": "Run Server",
            "code": "imaginary-tool --turbo-fix",
            "entries": [{"label": "imaginary-tool --turbo-fix"}],
        }
        self.assertTrue(any("unverified_code_or_command" in i for i in validate_visual_matches_evidence(bad_code, bundle)))

        # Placeholder labels & meaningless node names rejected
        bad_placeholders = {
            "archetype": "mechanism_flow",
            "headline": "Preview only",
            "nodes": [
                {"label": "Legacy Input", "sub": "TBD"},
                {"label": "Core Engine", "sub": "node 1"},
                {"label": "Verified Output", "sub": "Margin Pressure"},
                {"label": "step 2", "sub": "Legacy Friction"},
            ],
            "rows": [
                {"label": "Execution Speed", "left_val": "2.0s", "right_val": "14ms"},
            ],
        }
        issues_ph = validate_visual_matches_evidence(bad_placeholders, bundle)
        for marker in ("placeholder_text", "meaningless_diagram_label", "unverified_value_unit"):
            self.assertTrue(any(marker in i for i in issues_ph), f"Missing {marker} in {issues_ph}")

        # Duplicate before/after rejected
        bad_dup = {
            "archetype": "waffle_grid",
            "headline": "VRAM Split",
            "before": 24,
            "after": 24,
            "metric_before": "24 GiB",
            "metric_after": "24 GiB",
            "rows": [{"label": "Tier", "left_val": "4k", "right_val": "4k"}],
        }
        issues_dup = validate_visual_matches_evidence(bad_dup, bundle)
        self.assertTrue(any("duplicate_before_after" in i for i in issues_dup))
        self.assertTrue(any("duplicate_metric_before_after" in i for i in issues_dup))
        self.assertTrue(any("duplicate_row_comparison" in i for i in issues_dup))

        # Fabricated chart data & wrong unit rejected
        bad_chart = {
            "archetype": "economics_chart",
            "headline": "Growth Curve",
            "y_unit": "%",
            "series": [{"label": "Curve", "points": [25, 48, 72, 92], "raw_points": [25, 48, 72, 92]}],
            "metric_before": "48 MB",
        }
        issues_chart = validate_visual_matches_evidence(bad_chart, bundle)
        self.assertTrue(any("unverified_chart_point" in i for i in issues_chart), issues_chart)
        self.assertTrue(any("unverified_value_unit" in i and "48 MB" in i for i in issues_chart), issues_chart)

        # Condition mismatch (< 24 GiB paired with 256k when source says >= 48 GiB -> 256k)
        bad_cond = {
            "archetype": "clash_scorecard",
            "headline": "VRAM Mapping",
            "visual": {
                "kind": "comparison",
                "concept": "Tier Mapping",
                "rows": [
                    {"label": "< 24 GiB VRAM", "detail": "256k context"},
                    {"label": ">= 48 GiB VRAM", "detail": "256k context"},
                ],
            },
        }
        issues_cond = validate_visual_matches_evidence(bad_cond, bundle)
        self.assertTrue(any("mismatched_condition_value" in i for i in issues_cond), issues_cond)


class TestDirectorSemanticAndCompiler(unittest.TestCase):
    def test_director_defaults_editorial_v5_hook_audit_and_stale_cleanup(self) -> None:
        ld = _import_longform_director()
        from worker.verified_evidence import build_verified_evidence_bundle

        # Blueprint schema exposes hook_candidates and selected_hook_type
        bp = ld.LongformBlueprintSchema(
            title="Ollama Context Defaults",
            hero_tool_name="Ollama",
            thumbnail_metric="256K",
            thumbnail_circled_word="VRAM",
            yt_title="Ollama VRAM Context Defaults",
            yt_description="Verified breakdown",
            hook_candidates=["Your 48 GiB GPU still caps context silently."],
            selected_hook_type="pain_paradox",
            acts=[
                ld.LongformBlueprintAct(
                    act_title=ld.SIX_ACT_RETENTION_ARC[i]["title_hint"],
                    story_focus=ld.SIX_ACT_RETENTION_ARC[i]["instruction"],
                )
                for i in range(6)
            ],
        )
        self.assertEqual(bp.selected_hook_type, "pain_paradox")
        self.assertEqual(len(bp.hook_candidates), 1)

        # lint & audit flag missing hook/stakes/payoff
        weak_beats = [{"spoken_text": "Here is an overview of runtime configuration files.", "delivery_style": "clear direct calm steady engineering tone"}]
        lint_issues = ld.lint_conversational_chapter(weak_beats, act_index=0, total_acts=6)
        self.assertIn("missing_hook", lint_issues)
        self.assertIn("missing_stakes", lint_issues)
        self.assertIn("missing_payoff", lint_issues)

        audit = ld.audit_retention_structure({"chapters": [{"beats": weak_beats}]})
        self.assertFalse(audit["ok"])
        self.assertLess(audit["hook_score"], 4)

        # _convert_to_editorial_archetype clears stale payloads
        beat = {
            "archetype": "economics_chart",
            "headline": "Shift",
            "sublabel": "Sub",
            "series": [{"label": "A", "points": [1, 2]}],
            "rows": [{"label": "r", "left_val": "1", "right_val": "2"}],
            "nodes": [{"label": "n"}],
            "milestones": [{"stage_label": "2020", "title": "Start"}],
            "source_url": "https://example.com",
            "before": 1,
            "after": 2,
            "tracks": [{"label": "T", "segments": [1]}],
            "items": ["a", "b", "c"],
            "start_num": "10",
            "end_num": "20",
            "unit": "ms",
        }
        ld._convert_to_editorial_archetype(beat, "mechanism_flow")
        for stale in ("series", "rows", "milestones", "before", "after", "tracks", "items", "start_num", "end_num", "unit"):
            self.assertNotIn(stale, beat, f"Stale key {stale} survived conversion")
        self.assertEqual(beat["source_url"], "")

        # direct_longform_storyboard uses editorial_v5, passes >3800 chars, and keeps Act 1 rewrite only if score improves
        long_source = ("Background detail about KV caches and scheduling. " * 90) + "\n>= 48 GiB VRAM: 256k context.\n```bash\nOLLAMA_CONTEXT_LENGTH=32768 ollama serve\n```\n"
        bundle = build_verified_evidence_bundle(long_source, primary_url="https://ollama.com/docs/context")
        prompts = []

        def _mk_b(text, arch="mechanism_flow"):
            ws = text.split()
            return ld.LongformBeatV5Schema(
                archetype=arch,
                headline="Context Cap",
                sublabel="Tier Check",
                spoken_text=text,
                delivery_style="crisp calm steady direct engineering pacing",
                cue_phrases=[
                    ld.CuePhraseSchema(phrase=" ".join(ws[:2]), action="reveal_cue", target_index=0),
                    ld.CuePhraseSchema(phrase=" ".join(ws[-2:]), action="reveal_cue", target_index=1),
                ],
            )

        def _fake_llm(_sys, user_p, schema_cls, attempts=2):
            prompts.append(user_p)
            if schema_cls is ld.LongformBlueprintSchema:
                return bp
            if "Rewrite these beats" in user_p:
                # Worse rewrite (loses hook/stakes/payoff) should NOT replace Act 1
                return ld.LongformActBeatsV5Schema(
                    beats=[
                        _mk_b("Configuration parameters exist inside the runtime settings file.", "editorial_headline_hook"),
                        _mk_b("Operators inspect settings during deployment preparation windows.", "mechanism_flow"),
                        _mk_b("Documentation explains options for local workstation environments.", "clash_scorecard"),
                    ]
                )
            if "Act 1 of 6" in user_p:
                # Missing payoff (score 3) -> triggers bounded rewrite; rewrite is worse (score 1) -> keeps original!
                return ld.LongformActBeatsV5Schema(
                    beats=[
                        _mk_b("Your 48 GiB GPU silently caps context length during long prompts.", "editorial_headline_hook"),
                        _mk_b("Every extra conversation turn eats memory until latency stalls badly.", "mechanism_flow"),
                        _mk_b("Checking allocation prevents surprise slowdowns on local hardware.", "clash_scorecard"),
                    ]
                )
            if "Act 4 of 6" in user_p:
                return ld.LongformActBeatsV5Schema(
                    beats=[
                        _mk_b("Set OLLAMA_CONTEXT_LENGTH=32768 before calling ollama serve on your host.", "mechanism_flow"),
                        _mk_b("Confirm the active window matches your configured tier limit.", "clash_scorecard"),
                        _mk_b("Measure memory headroom before adding concurrent request streams.", "story_metaphor_stage"),
                    ]
                )
            return ld.LongformActBeatsV5Schema(
                beats=[
                    _mk_b(f"Runtime stage observes fresh queue pressure across active workers here.", "mechanism_flow"),
                    _mk_b(f"Memory telemetry tracks allocation shifts during sustained batching.", "story_metaphor_stage"),
                    _mk_b(f"Operators verify stability under target prompt sizes every release.", "clash_scorecard"),
                ]
            )

        with patch("worker.longform_director._call_llm_with_retry", side_effect=_fake_llm):
            sb = ld.direct_longform_storyboard(None, source_text="tiny", evidence_bundle=bundle)
        self.assertEqual(sb["visual_world"], "editorial_v5")
        self.assertEqual(sb["source_sha256"], bundle.source_sha256)
        self.assertTrue(any("256k context" in p for p in prompts))
        self.assertIn("48 GiB GPU silently caps", sb["chapters"][0]["beats"][0]["spoken_text"])

    def test_semantic_validation_unitless_words_and_snake_case_guard(self) -> None:
        from worker.longform_semantic import Visual, validate
        from worker.verified_evidence import build_verified_evidence_bundle

        src = "At >= 48 GiB VRAM, Ollama sets a 256k context default. At < 24 GiB VRAM, it sets 4k context."
        bundle = build_verified_evidence_bundle(src)
        scene = {"archetype": "mechanism_flow", "headline": "VRAM Tiers", "spoken_text": src}

        bad_unitless = Visual(
            kind="metric",
            basis="source",
            quote=">= 48 GiB VRAM, Ollama sets a 256k context default.",
            concept="VRAM Tiers",
            objective="Compare VRAM tiers",
            rows=[
                {"label": "forty-eight", "detail": "256k context"},
                {"label": "< 24 GiB VRAM", "detail": "4k context"},
            ],
        )
        with self.assertRaisesRegex(ValueError, "unitless"):
            validate(bad_unitless, scene, "", evidence_bundle=bundle)

        bad_snake = Visual(
            kind="architecture",
            basis="source",
            quote=">= 48 GiB VRAM, Ollama sets a 256k context default.",
            concept="editorial_headline_hook",
            objective="Compare VRAM tiers",
            rows=[
                {"label": "VRAM", "detail": "48 GiB tier"},
                {"label": "Ollama", "detail": "256k default"},
            ],
        )
        with self.assertRaisesRegex(ValueError, "snake_case"):
            validate(bad_snake, scene, "", evidence_bundle=bundle)

    def test_semantic_attach_grounds_paraphrased_source_quote(self) -> None:
        from worker.longform_semantic import Visual, attach, ground_verbatim_quote
        from worker.verified_evidence import build_verified_evidence_bundle

        src = "Xbox Cloud Gaming sync failed after the January outage. Players could not resume sessions."
        spoken = "Xbox Cloud Gaming sync failed after the January outage."
        paraphrased = "Cloud gaming sync broke during the January outage."
        grounded = ground_verbatim_quote(paraphrased, spoken, src)
        self.assertIn(grounded, src)
        self.assertGreaterEqual(len(grounded), 12)

        bundle = build_verified_evidence_bundle(src)
        scene = {
            "archetype": "mechanism_flow",
            "headline": "Sync failure",
            "spoken_text": spoken,
            "micro_beats": [{}, {}],
        }
        visual = Visual(
            kind="process",
            basis="source",
            quote=paraphrased,
            concept="Sync failure",
            objective="Show the verified outage sequence",
            rows=[
                {"label": "Xbox Cloud", "detail": "sync failed"},
                {"label": "January", "detail": "outage window"},
            ],
        )
        attach(scene, visual, src, evidence_bundle=bundle)
        self.assertIn(scene["visual"]["quote"], src)

    def test_semantic_attach_repairs_architecture_label_from_source(self) -> None:
        from worker.longform_semantic import Visual, attach
        from worker.verified_evidence import build_verified_evidence_bundle

        src = (
            "Xbox Cloud Gaming sync failed after the January outage. "
            "The geographic scope of the failure covered multiple regions."
        )
        bundle = build_verified_evidence_bundle(src)
        scene = {
            "archetype": "mechanism_flow",
            "headline": "Outage scope",
            "spoken_text": "The geographic scope of the failure covered multiple regions.",
            "micro_beats": [{}, {}],
        }
        visual = Visual(
            kind="architecture",
            basis="source",
            quote="Xbox Cloud Gaming sync failed after the January outage.",
            concept="Outage scope",
            objective="Show the verified failure scope",
            rows=[
                {"label": "geographic scope", "detail": "multiple regions"},
                {"label": "Xbox Cloud", "detail": "sync failed"},
            ],
        )
        attach(scene, visual, src, evidence_bundle=bundle)
        self.assertIn("geographic scope", scene["visual"]["quote"].casefold())
        self.assertIn(scene["visual"]["quote"], src)

    def test_semantic_attach_repairs_literal_detail_from_source(self) -> None:
        from worker.longform_semantic import Visual, attach
        from worker.verified_evidence import build_verified_evidence_bundle

        src = "Xbox Cloud Gaming sync failed after the January outage. Error code XSYNC-401 appeared in the session log."
        bundle = build_verified_evidence_bundle(src)
        scene = {
            "archetype": "mechanism_flow",
            "headline": "Sync error",
            "spoken_text": "Error code XSYNC-401 appeared in the session log.",
            "micro_beats": [{}, {}],
        }
        visual = Visual(
            kind="evidence",
            basis="source",
            quote="Xbox Cloud Gaming sync failed after the January outage.",
            concept="Sync error",
            objective="Show the verified session error",
            rows=[
                {"label": "Error code", "detail": "XSYNC-401"},
                {"label": "Session log", "detail": "paraphrased failure"},
            ],
        )
        attach(scene, visual, src, evidence_bundle=bundle)
        self.assertIn("XSYNC-401", scene["visual"]["quote"])
        for row in scene["visual"]["rows"]:
            self.assertIn(row["detail"], scene["visual"]["quote"])

    def test_semantic_fallback_visual_is_source_grounded(self) -> None:
        from worker.longform_semantic import attach, fallback_grounded_visual
        from worker.verified_evidence import build_verified_evidence_bundle

        src = "Xbox Cloud Gaming sync failed after the January outage. Players could not resume sessions."
        bundle = build_verified_evidence_bundle(src)
        scene = {
            "archetype": "mechanism_flow",
            "headline": "Sync failure",
            "spoken_text": "Players could not resume sessions after the outage.",
            "micro_beats": [{}, {}],
        }
        visual = fallback_grounded_visual(scene, src)
        attach(scene, visual, src, evidence_bundle=bundle)
        self.assertIn(scene["visual"]["quote"], src)
        self.assertGreaterEqual(len(scene["visual"]["rows"]), 2)

    def test_compile_micro_beats_clears_stale_payloads_preserves_motion_and_gates_evidence(self) -> None:
        from worker.compile_micro_beats import (
            compile_micro_beats,
            compute_structural_similarity,
            compute_visual_fingerprint,
        )
        from worker.longform_progression import direct_scene, validate_scene
        from worker.verified_evidence import build_verified_evidence_bundle

        # direct_scene preserves semantic primitive/camera/sfx and diversifies transitions
        sc = {
            "archetype": "mechanism_flow",
            "headline": "Flow",
            "scene_index": 1,
            "act_index": 2,
            "startFrame": 0,
            "durationInFrames": 120,
            "transitionOutFrames": 8,
            "micro_beats": [
                {"frame": 0, "t_sec": 0.0, "primitive": "camera_punch", "camera": {"x": -110.0, "y": -18.0, "scale": 1.13}, "intensity": "punch", "sfx": "soft_thud"},
                {"frame": 40, "t_sec": 1.6667, "primitive": "path_pulse", "camera": {"x": 95.0, "y": 14.0, "scale": 1.10}, "intensity": "punch", "sfx": "wood_tick"},
                {"frame": 80, "t_sec": 3.3333, "primitive": "stat_pop", "camera": {"x": -65.0, "y": 24.0, "scale": 1.16}, "intensity": "punch", "sfx": "alert_chime"},
            ],
        }
        direct_scene(sc, 24, [], prev_transition="circle_reveal")
        validate_scene(sc, 24)
        self.assertEqual([b["primitive"] for b in sc["micro_beats"]], ["camera_punch", "path_pulse", "stat_pop"])
        self.assertEqual(sc["micro_beats"][0]["camera"]["scale"], 1.13)
        self.assertEqual(sc["micro_beats"][0]["sfx"], "soft_thud")
        self.assertNotEqual(sc["transition"], "circle_reveal")

        # compile_micro_beats clears stale payloads on split/dedup and strips ungrounded evidence
        bundle = build_verified_evidence_bundle("Ollama sets 4k context below 24 GiB VRAM and 256k context at 48 GiB VRAM.")
        storyboard = {
            "title": "VRAM Context",
            "total_duration_sec": 12.0,
            "chapters": [
                {
                    "chapter_index": 1,
                    "chapter_title": "Act 1",
                    "start_sec": 0.0,
                    "end_sec": 12.0,
                    "beats": [
                        {
                            "archetype": "mechanism_flow",
                            "headline": "Fake Node Test",
                            "spoken_text": "One two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen.",
                            "start_sec": 0.0,
                            "end_sec": 8.0,
                            "nodes": [{"label": "Legacy Input", "sub": "TBD"}, {"label": "Core Engine", "sub": "node 1"}],
                            "rows": [{"label": "Speed", "left_val": "2.0s", "right_val": "14ms"}],
                            "series": [{"label": "Fake", "points": [25, 48, 72, 92]}],
                        },
                        {
                            "archetype": "mechanism_flow",
                            "headline": "Next Beat",
                            "spoken_text": "Alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu.",
                            "start_sec": 8.0,
                            "end_sec": 12.0,
                            "nodes": [{"label": "VRAM", "sub": "24 GiB"}, {"label": "Context", "sub": "4k"}],
                        },
                    ],
                }
            ],
        }
        props = compile_micro_beats(storyboard, fps=24, evidence_bundle=bundle)
        # Split/dedup cleared stale incompatible payloads & evidence gate stripped fake nodes
        self.assertTrue(props.get("evidence_validation_issues"))
        self.assertNotIn("nodes", props["scenes"][0])
        self.assertNotIn("rows", props["scenes"][1])
        self.assertNotIn("series", props["scenes"][1])
        # Consecutive scenes never share the same transition
        transitions = [s["transition"] for s in props["scenes"]]
        for i in range(1, len(transitions)):
            self.assertNotEqual(transitions[i], transitions[i - 1])

        fp = compute_visual_fingerprint(props)
        self.assertAlmostEqual(compute_structural_similarity(fp, fp), 1.0, places=2)


class TestFetchupMotionDiversityAndToolkit(unittest.TestCase):
    def test_history_filters_status_and_format_mode_and_retains_theme(self) -> None:
        from worker.fetchup_motion import history

        rows = [
            {"id": "j1", "status": "published", "format_mode": "long_16x9", "storyboard_json": {"format_mode": "long_16x9", "themePreset": "orchard", "motion_plan": {"themePreset": "orchard", "primary": "product", "opening": "product/orbit", "layout": ["product/orbit", "iso/stack"], "transitions": ["cut", "iris"], "shots": [{"component": "product/orbit", "camera": "orbit", "purpose": "hook", "cue": 0.4, "transition": "cut"}]}}},
            {"id": "j2", "status": "failed", "format_mode": "long_16x9", "storyboard_json": {"format_mode": "long_16x9", "motion_plan": {"primary": "dev", "opening": "dev/diff", "layout": ["dev/diff"], "transitions": ["cut"], "shots": []}}},
            {"id": "j3", "status": "published", "format_mode": "short_9x16", "storyboard_json": {"format_mode": "short_9x16", "motion_plan": {"primary": "type", "opening": "type/poster", "layout": ["type/poster"], "transitions": ["cut"], "shots": []}}},
            {"id": "j4", "status": "awaiting_review", "format_mode": "long_16x9", "storyboard_json": {"format_mode": "long_16x9", "themePreset": "marine", "scenes": [{"archetype": "editorial_headline_hook", "transition": "slide_left"}]}},
            {"id": "self", "status": "published", "format_mode": "long_16x9", "storyboard_json": {"format_mode": "long_16x9", "scenes": [{"archetype": "mechanism_flow"}]}},
        ]
        sb = _FakeSupabase(rows)
        long_hist = history(sb, "self", format_mode="long_16x9")
        self.assertEqual(len(long_hist), 2)
        self.assertEqual(long_hist[0]["themePreset"], "orchard")
        self.assertEqual(long_hist[1]["themePreset"], "marine")
        self.assertIn("visual_fingerprint", long_hist[0])
        self.assertIn("motion_structures", long_hist[0])

    def test_visual_fingerprint_flags_duplicates_and_passes_diverse(self) -> None:
        from worker.fetchup_motion import build_visual_fingerprint, compare_visual_fingerprints

        board_a = {
            "themePreset": "terminal",
            "scenes": [
                {"archetype": "editorial_headline_hook", "transition": "slide_left", "micro_beats": [{"primitive": "reveal_element", "camera": {"x": 0, "y": 0, "scale": 1}}]},
                {"archetype": "mechanism_flow", "transition": "iris", "micro_beats": [{"primitive": "path_pulse", "camera": {"x": -110, "y": -18, "scale": 1.13}}]},
                {"archetype": "clash_scorecard", "transition": "shutter", "micro_beats": [{"primitive": "stat_pop", "camera": {"x": 95, "y": 14, "scale": 1.10}}]},
            ],
            "motion": [
                {"component": "dev/terminal", "camera": "push", "transition": "cut", "purpose": "hook", "cue": 0.4},
                {"component": "iso/chain", "camera": "orbit", "transition": "iris", "purpose": "process", "cue": 0.5},
                {"component": "data/bars", "camera": "snap", "transition": "shutter", "purpose": "comparison", "cue": 0.6},
            ],
        }
        fp_a = build_visual_fingerprint(board_a)
        rep_dup = compare_visual_fingerprints(fp_a, [fp_a])
        self.assertTrue(rep_dup["too_repetitive"])
        for v in (
            "repeated_opening_scene",
            "repeated_scene_sequence",
            "repeated_layout_structure",
            "repeated_camera_choreography",
            "repeated_transition_pattern",
            "repeated_component_selection",
            "repeated_motion_structure",
        ):
            self.assertIn(v, rep_dup["violations"])

        board_b = {
            "themePreset": "orchard",
            "scenes": [
                {"archetype": "evidence_press_card", "transition": "diagonal_wipe", "micro_beats": [{"primitive": "highlight_sweep", "camera": {"x": 70, "y": -24, "scale": 1.08}}]},
                {"archetype": "waffle_grid", "transition": "circle_reveal", "micro_beats": [{"primitive": "camera_punch", "camera": {"x": -65, "y": 24, "scale": 1.16}}]},
                {"archetype": "timeline_escalation", "transition": "zoom_through", "micro_beats": [{"primitive": "reveal_element", "camera": {"x": 0, "y": -10, "scale": 1.04}}]},
            ],
            "motion": [
                {"component": "documentary/press", "camera": "drift", "transition": "diagonal_wipe", "purpose": "evidence", "cue": 0.3},
                {"component": "product/explode", "camera": "crane", "transition": "circle_reveal", "purpose": "product", "cue": 0.7},
                {"component": "type/poster", "camera": "orbit", "transition": "zoom_through", "purpose": "conclusion", "cue": 0.5},
            ],
        }
        fp_b = build_visual_fingerprint(board_b)
        rep_div = compare_visual_fingerprints(fp_b, [fp_a])
        self.assertFalse(rep_div["too_repetitive"], rep_div)
        self.assertLess(rep_div["max_similarity"], 0.4)

    def test_longform_toolkit_theme_rotation_ranked_pillars_and_cta_entries(self) -> None:
        from worker.longform_toolkit import direct_toolkit

        props = {
            "fps": 24,
            "caption_groups": [],
            "scenes": [
                {"archetype": "editorial_headline_hook", "headline": "Hook", "start_sec": 0.0, "end_sec": 4.0, "startFrame": 0, "durationInFrames": 104, "transitionOutFrames": 8, "micro_beats": []},
                {"archetype": "clash_scorecard", "headline": "Compare Tiers", "spoken_text": "Rank both options side by side.", "start_sec": 4.0, "end_sec": 8.0, "startFrame": 96, "durationInFrames": 104, "transitionOutFrames": 8, "micro_beats": []},
                {"archetype": "mechanism_flow", "headline": "Next Steps", "spoken_text": "Run ollama serve today. Verify memory limits before shipping.", "is_final_beat": True, "start_sec": 8.0, "end_sec": 12.0, "startFrame": 192, "durationInFrames": 96, "transitionOutFrames": 0, "micro_beats": []},
            ],
            "motion": [
                {"seed": 1, "metrics": [], "code": ""},
                {"seed": 2, "metrics": [{"label": "Base", "value": 4}, {"label": "Max", "value": 256}], "code": ""},
                {"seed": 3, "metrics": [], "code": ""},
            ],
        }
        # themePreset takes precedence over primary!
        past = [{"themePreset": "terminal", "primary": "dev"}]
        used = direct_toolkit(props, "Python CLI Developer Agent", "", past, source="ollama serve")
        self.assertNotEqual(props["themePreset"], "terminal")
        self.assertIn("ranked_pillars", used)
        self.assertEqual(len(props["scenes"][1]["entries"]), 2)
        self.assertIn("animated_cta_card", used)
        self.assertTrue(props["scenes"][2]["entries"], "Expected grounded CTA entries")


class TestRemotionV3Invariants(unittest.TestCase):
    def test_insider_force_longform_unblocks_native_scenes_and_removes_dup_bar(self) -> None:
        lf_src = (ROOT / "remotion" / "src" / "InsiderForceLongform.tsx").read_text(encoding="utf-8")
        self.assertIn("export const hasValidatedNativePayload", lf_src)
        self.assertIn("export const computeFullCanvasRatio", lf_src)
        self.assertIn("brandLabel", lf_src)
        self.assertNotIn("<span>FetchUp</span>", lf_src)
        self.assertLess(lf_src.index("useNativeScene ?"), lf_src.index(") : shot ? ("))
        self.assertIn("semanticVisual", lf_src)
        self.assertIn('scene.visual?.layout !== "native"', lf_src)
        self.assertNotIn("Top y=0 progress bar lives outside CameraRig25D", lf_src)
        self.assertIn("TRANSITION_CYCLE", lf_src)

    def test_zero_fake_fallback_defaults_across_remotion_scenes(self) -> None:
        banned = (
            "Legacy Input",
            "Core Engine",
            "Verified Output",
            "2.0s",
            "14ms",
            "25, 48, 72, 92",
            "Margin Pressure",
            "Legacy Friction",
        )
        scenes_dir = ROOT / "remotion" / "src" / "scenes"
        for path in sorted(scenes_dir.glob("*.tsx")):
            text = path.read_text(encoding="utf-8")
            for needle in banned:
                self.assertNotIn(needle, text, f"Found fake default {needle!r} in {path.name}")

        story_src = (scenes_dir / "StoryMetaphorScene.tsx").read_text(encoding="utf-8")
        self.assertIn("sanitizeSvgMarkup", story_src)
        self.assertIn("dangerouslySetInnerHTML", story_src)

        iso_src = (ROOT / "remotion" / "src" / "components" / "IsometricTechSvgs.tsx").read_text(encoding="utf-8")
        self.assertIn("explicitNonMemoryKind", iso_src)
        self.assertIn("!explicitNonMemoryKind && MEMORY_KEYWORDS.test", iso_src)

        types_src = (ROOT / "remotion" / "src" / "types.ts").read_text(encoding="utf-8")
        self.assertIn('"morph"', types_src)
        self.assertIn("full_canvas_ratio", types_src)
        self.assertIn("k==='ranked_pillars'?2:3", types_src)


if __name__ == "__main__":
    unittest.main()
