"""Focused v2 unit tests for 6-act developer retention structure, hard grounding, and cross-act dedup."""

from __future__ import annotations

import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent


def _import_with_optional_director_stub():
    """Allow importing worker.longform_director in minimal VMs without leaking stubs to other test modules."""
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
        from worker import longform_resilience as _lr
        from worker import longform_semantic as _ls
        return _ld, _lr, _ls
    finally:
        if injected:
            sys.modules.pop("worker.director_agent", None)
            if not had_bare:
                sys.modules.pop("director_agent", None)


_ld, _lr, _ls = _import_with_optional_director_stub()
CuePhraseSchema = _ld.CuePhraseSchema
LongformActBeatsV5Schema = _ld.LongformActBeatsV5Schema
LongformBeatV5Schema = _ld.LongformBeatV5Schema
LongformBlueprintAct = _ld.LongformBlueprintAct
LongformBlueprintSchema = _ld.LongformBlueprintSchema
SIX_ACT_RETENTION_ARC = _ld.SIX_ACT_RETENTION_ARC
_enforce_v5_editorial_rules = _ld._enforce_v5_editorial_rules
audit_retention_structure = _ld.audit_retention_structure
direct_longform_storyboard = _ld.direct_longform_storyboard
extract_source_commands_and_snippets = _ld.extract_source_commands_and_snippets
has_actionable_implementation_step = _ld.has_actionable_implementation_step
lint_conversational_chapter = _ld.lint_conversational_chapter
validate_implementation_act = _ld.validate_implementation_act
build_full_canvas_scene_fallback = _lr.build_full_canvas_scene_fallback
detect_cross_act_repeats = _lr.detect_cross_act_repeats
recover_director_validation_errors = _lr.recover_director_validation_errors
repair_repeated_chapters = _lr.repair_repeated_chapters
strip_cross_act_repeats = _lr.strip_cross_act_repeats
Detail = _ls.Detail
Finding = _ls.Finding
Review = _ls.Review
Visual = _ls.Visual
collect_review_issues = _ls.collect_review_issues
find_ungrounded_dramatic_stats = _ls.find_ungrounded_dramatic_stats
review_story = _ls.review_story
validate_visual = _ls.validate
from worker.opening_hooks import (  # noqa: E402
    apply_opening_to_longform,
    assess_hook_stakes_payoff,
    clamp_headline,
    is_weak_opening,
)


def _mk_beat(spoken: str, headline: str = "Mechanism Step", archetype: str = "mechanism_flow") -> LongformBeatV5Schema:
    words = spoken.split()
    p1 = " ".join(words[:2]) if len(words) >= 2 else headline
    p2 = " ".join(words[-2:]) if len(words) >= 4 else headline
    return LongformBeatV5Schema(
        archetype=archetype,
        headline=headline,
        sublabel="Grounded Step",
        spoken_text=spoken,
        delivery_style="crisp, measured, direct engineering tone with steady pacing",
        cue_phrases=[
            CuePhraseSchema(phrase=p1, action="reveal_cue", target_index=0),
            CuePhraseSchema(phrase=p2, action="reveal_cue", target_index=1),
        ],
    )


def _mk_blueprint(acts_count: int = 6) -> LongformBlueprintSchema:
    return LongformBlueprintSchema(
        title="Ollama Context Length Defaults Explained",
        hero_tool_name="Ollama",
        hero_domain="ollama.com",
        thumbnail_metric="256K CAP",
        thumbnail_circled_word="VRAM",
        thumbnail_category="RUNTIME",
        yt_title="How Ollama Context Defaults Affect Your GPU Memory",
        yt_description="Verified mechanism and exact command.",
        yt_tags=["Ollama", "VRAM", "LLM"],
        acts=[
            LongformBlueprintAct(
                act_title=SIX_ACT_RETENTION_ARC[i]["title_hint"],
                short_stinger_title=f"Act {i + 1}",
                story_focus=SIX_ACT_RETENTION_ARC[i]["instruction"],
                assigned_source_url="",
                takeaway_rule="Verify VRAM limits before scaling context.",
            )
            for i in range(acts_count)
        ],
    )


class V2LongformDirectorTests(unittest.TestCase):
    def test_six_act_retention_arc_windows_and_roles(self) -> None:
        self.assertEqual(len(SIX_ACT_RETENTION_ARC), 6)
        self.assertEqual(
            [a["window"] for a in SIX_ACT_RETENTION_ARC],
            ["0-25s", "25-75s", "75-180s", "180-270s", "270-330s", "last 20s"],
        )
        self.assertEqual(
            [a["role"] for a in SIX_ACT_RETENTION_ARC],
            [
                "hook_stakes_payoff",
                "real_use_case",
                "how_it_works",
                "how_to_implement",
                "benefits_catch_roadmap",
                "actionable_end",
            ],
        )

    def test_opening_hooks_bans_filler_assesses_hsp_and_clamps_43(self) -> None:
        for filler in (
            "Welcome back to the channel.",
            "Hey guys, today we're looking at caching.",
            "Alright everyone, let's dive in.",
            "In today's video we cover KV cache.",
            "Let's jump right in!",
        ):
            self.assertTrue(is_weak_opening(filler), filler)

        strong = (
            "Your local model silently truncates long prompts after you pay for 48 GiB VRAM. "
            "By the end, you'll know the exact flag to inspect and override the default safely."
        )
        assessment = assess_hook_stakes_payoff(strong)
        self.assertTrue(assessment["ok"], assessment)

        weak = "Welcome back. Let's look at a runtime setting."
        weak_assessment = assess_hook_stakes_payoff(weak)
        self.assertFalse(weak_assessment["ok"])
        self.assertIn("filler_opening", weak_assessment["missing"])

        long_head = "Local AI Context Window Growth Consumes GPU Memory and Stops the Batch"
        clamped = clamp_headline(long_head, 43)
        self.assertLessEqual(len(clamped), 43)
        self.assertLessEqual(len(clamped.encode("utf-16-le")), 86)
        self.assertTrue(long_head.startswith(clamped))
        self.assertNotIn(clamped.split()[-1].lower(), {"and", "or", "with", "of", "the", "for", "to", "from"})

        board = {
            "chapters": [{
                "beats": [{
                    "spoken_text": "Welcome back. Your deploy crashed when the config key expired.",
                    "headline": "Welcome back",
                }]
            }]
        }
        apply_opening_to_longform(
            board,
            source_text="Your deploy crashed when the config key expired.",
            instructions='First line: "Your deploy crashed when the config key expired and dropped requests."',
        )
        self.assertLessEqual(len(board["chapters"][0]["beats"][0]["headline"]), 43)
        self.assertIn("opening_assessment", board["meta"])

    def test_extract_and_validate_source_commands_and_fake_boilerplate(self) -> None:
        source = (
            "Ollama defaults: < 24 GiB VRAM: 4k context, 24-48 GiB VRAM: 32k context, >= 48 GiB VRAM: 256k context.\n"
            "Set the context explicitly before launching:\n"
            "```bash\n"
            "OLLAMA_CONTEXT_LENGTH=32768 ollama serve\n"
            "```\n"
            "Or run `pip install ollama` and verify with `curl http://localhost:11434/api/tags`."
        )
        cmds = extract_source_commands_and_snippets(source)
        self.assertTrue(any("OLLAMA_CONTEXT_LENGTH=32768 ollama serve" in c for c in cmds), cmds)
        self.assertTrue(any("pip install ollama" in c for c in cmds), cmds)

        good_act4 = [{"spoken_text": "Set OLLAMA_CONTEXT_LENGTH=32768 before starting ollama serve so your server keeps a 32k window."}]
        ok, _ = has_actionable_implementation_step(good_act4, source)
        self.assertTrue(ok)

        hallucinated_act4 = [{"spoken_text": "Run imaginary-cli --turbo-mode on your workstation."}]
        ok_bad, reason_bad = has_actionable_implementation_step(hallucinated_act4, source)
        self.assertFalse(ok_bad)
        self.assertEqual(reason_bad, "missing_source_grounded_implementation_step")

        # Act 4 allows source-verified pip install, while systemd/pm2 remain banned always
        issues_impl = lint_conversational_chapter(
            [{"spoken_text": "Run pip install ollama to test the client right now.", "delivery_style": "clear direct calm steady engineering pacing"}],
            act_index=3,
            total_acts=6,
            source_text=source,
        )
        self.assertNotIn("fake_tutorial_command_in_speech", issues_impl)

        issues_boilerplate = lint_conversational_chapter(
            [{"spoken_text": "Run systemd and pm2 start with nano .env to keep it alive.", "delivery_style": "clear direct calm steady engineering pacing"}],
            act_index=3,
            total_acts=6,
            source_text=source,
        )
        self.assertIn("fake_tutorial_command_in_speech", issues_boilerplate)

    def test_direct_longform_repairs_or_rejects_missing_act4_implementation(self) -> None:
        source = (
            "VRAM tiers: < 24 GiB VRAM: 4k context, 24-48 GiB VRAM: 32k context, >= 48 GiB VRAM: 256k context.\n"
            "Run:\n```bash\nOLLAMA_CONTEXT_LENGTH=32768 ollama serve\n```\n"
            "Guide: https://fetchup.xyz/guides/ollama-context"
        )
        bp = _mk_blueprint(6)
        calls = {"repair": 0, "prompts": []}

        def _make_act(act_num: int, include_cmd: bool = False) -> LongformActBeatsV5Schema:
            if act_num == 1:
                b0 = _mk_beat(
                    "Your 32k prompt silently shrinks when GPU defaults kick in. By the end, you'll know the exact flag to verify it.",
                    "Silent Prompt Cap",
                    "editorial_headline_hook",
                )
            elif act_num == 4 and include_cmd:
                b0 = _mk_beat(
                    "Set OLLAMA_CONTEXT_LENGTH=32768 before calling ollama serve so the runtime honors your configured ceiling.",
                    "Set Context Env",
                )
            elif act_num == 6:
                b0 = _mk_beat(
                    "Run a two-minute prompt check today and compare allocated memory against the guide on FetchUp.",
                    "Two-Minute Check",
                )
            else:
                b0 = _mk_beat(
                    f"Act {act_num} traces unique runtime state transitions across scheduler queues during active inference work.",
                    f"Act {act_num} Detail",
                )
            return LongformActBeatsV5Schema(
                beats=[
                    b0,
                    _mk_beat(
                        f"Act {act_num} second beat inspects tensor buffer layouts without replaying earlier metaphors or tables.",
                        f"Act {act_num} Layout",
                        "story_metaphor_stage",
                    ),
                    _mk_beat(
                        f"Act {act_num} third beat confirms operator tradeoffs around latency and memory overhead in service.",
                        f"Act {act_num} Tradeoff",
                        "clash_scorecard",
                    ),
                ]
            )

        def _fake_llm_repair_ok(sys_p, user_p, schema_cls, attempts=2):
            calls["prompts"].append(user_p)
            if schema_cls is LongformBlueprintSchema:
                return bp
            if "missing a concrete runnable/actionable step" in user_p:
                calls["repair"] += 1
                return _make_act(4, include_cmd=True)
            for n in range(1, 7):
                if f"Act {n} of 6" in user_p:
                    return _make_act(n, include_cmd=False)
            return _make_act(2, include_cmd=False)

        with patch("worker.longform_director._call_llm_with_retry", side_effect=_fake_llm_repair_ok):
            sb = direct_longform_storyboard(None, source_text=source)

        self.assertEqual(calls["repair"], 1)
        self.assertTrue(sb["retention_audit"]["implementation_step"]["ok"])
        self.assertTrue(any("fetchup.xyz/guides/ollama-context" in p for p in calls["prompts"]))
        self.assertNotIn("That shift reshapes how", json.dumps(sb))

        # Bounded fail-closed reject when repair still returns zero source-grounded commands
        repair_tries = {"n": 0}

        def _fake_llm_repair_fails(sys_p, user_p, schema_cls, attempts=2):
            if schema_cls is LongformBlueprintSchema:
                return bp
            if "missing a concrete runnable/actionable step" in user_p:
                repair_tries["n"] += 1
                return _make_act(4, include_cmd=False)
            for n in range(1, 7):
                if f"Act {n} of 6" in user_p:
                    return _make_act(n, include_cmd=False)
            return _make_act(2, include_cmd=False)

        with patch("worker.longform_director._call_llm_with_retry", side_effect=_fake_llm_repair_fails):
            with self.assertRaisesRegex(ValueError, "missing source-grounded implementation step"):
                direct_longform_storyboard(None, source_text=source)
        self.assertEqual(repair_tries["n"], 1)

    def test_cross_act_dedup_catches_and_strips_analogies_tiers_and_frameworks(self) -> None:
        sb = {
            "chapters": [
                {
                    "chapter_title": "Act 1",
                    "beats": [
                        {"headline": "Desk", "spoken_text": "Think of context like desk space that fills fast. Defaults cover 4k, 32k, and 256k tokens."},
                        {"headline": "Steps", "spoken_text": "Three checks keep GPUs stable: first measure VRAM, second cap batching, third watch latency."},
                    ],
                },
                {
                    "chapter_title": "Act 2",
                    "beats": [
                        {"headline": "Workflow", "spoken_text": "Support chats fail under bursts. Remember the desk space fills fast when prompts grow."},
                    ],
                },
                {
                    "chapter_title": "Act 3",
                    "beats": [
                        {"headline": "Tiers", "spoken_text": "Memory allocation separates into 4k, 32k, and 256k tiers. Buffers grow linearly with tokens."},
                    ],
                },
                {
                    "chapter_title": "Act 4",
                    "beats": [
                        {"headline": "CLI", "spoken_text": "Run ollama serve --ctx-size 32768 to cap the 4k, 32k, and 256k tiers explicitly."},
                    ],
                },
                {
                    "chapter_title": "Act 5",
                    "beats": [
                        {"headline": "Catch", "spoken_text": "Three checks keep GPUs stable: first measure VRAM, second cap batching, third watch latency."},
                    ],
                },
            ]
        }
        hits = detect_cross_act_repeats(sb)
        kinds = {h["kind"] for h in hits}
        self.assertIn("repeated_analogy", kinds)
        self.assertIn("repeated_stat_tier", kinds)
        self.assertIn("repeated_framework", kinds)

        actions = strip_cross_act_repeats(sb, protect_act_indices={3})
        self.assertTrue(actions)
        # Repeated analogy sentence stripped from Act 2 while preserving grounded first sentence
        self.assertNotIn("desk space", sb["chapters"][1]["beats"][0]["spoken_text"].lower())
        self.assertIn("Support chats fail under bursts.", sb["chapters"][1]["beats"][0]["spoken_text"])
        # Repeated tier sentence stripped from Act 3 while preserving grounded second sentence
        self.assertNotIn("256k", sb["chapters"][2]["beats"][0]["spoken_text"].lower())
        self.assertIn("Buffers grow linearly with tokens.", sb["chapters"][2]["beats"][0]["spoken_text"])
        # Act 4 CLI command line is protected from stripping
        self.assertIn("ollama serve --ctx-size 32768", sb["chapters"][3]["beats"][0]["spoken_text"])
        # Repeated 3-step framework flagged without fabricating filler
        self.assertTrue(any(a["kind"] == "repeated_framework" and a["action"] == "flagged" for a in actions))

        # No fabricated boilerplate in resilience helpers or _enforce_v5_editorial_rules
        fallback = build_full_canvas_scene_fallback({"headline": "GPU Cap", "spoken_text": ""}, 0)
        self.assertEqual(fallback["spoken_text"], "GPU Cap")
        self.assertNotIn("cost and reliability curve", json.dumps(fallback))
        dup_sb = {
            "title": "Test",
            "chapters": [
                {"chapter_title": "A1", "beats": [{"headline": "H1", "spoken_text": "Unique sentence alpha stays grounded here.", "archetype": "mechanism_flow", "cue_phrases": [{"phrase": "Unique sentence", "action": "reveal_cue", "target_index": 0}, {"phrase": "grounded here", "action": "reveal_cue", "target_index": 1}]}]},
                {"chapter_title": "A2", "beats": [{"headline": "H2", "spoken_text": "Unique sentence alpha stays grounded here.", "archetype": "story_metaphor_stage", "cue_phrases": [{"phrase": "Unique sentence", "action": "reveal_cue", "target_index": 0}, {"phrase": "grounded here", "action": "reveal_cue", "target_index": 1}]}]},
            ],
        }
        enforced = _enforce_v5_editorial_rules(dup_sb)
        self.assertNotIn("That shift reshapes how", json.dumps(enforced))
        self.assertTrue(enforced.get("dedup_flags"))

        rec_sb = {
            "chapters": [{
                "chapter_title": "A1",
                "beats": [
                    {"headline": "VRAM Limit", "spoken_text": "   "},
                    {"headline": "Batch Queue", "spoken_text": "Queued prompts wait for free KV memory."},
                ],
            }]
        }
        recovered = recover_director_validation_errors(rec_sb)
        self.assertNotIn("changes system behavior", json.dumps(recovered))
        self.assertNotIn("underlying constraint", json.dumps(recovered))

        # repair_repeated_chapters triggers on cross-act analogies even without exact sentence duplication
        with patch("worker.longform_resilience.call_with_fallback", side_effect=RuntimeError("offline")):
            repair_repeated_chapters(
                {
                    "chapters": [
                        {"chapter_title": "Act 1", "beats": [{"headline": "A", "spoken_text": "Your cache acts like a bookshelf holding active pages."}]},
                        {"chapter_title": "Act 2", "beats": [{"headline": "B", "spoken_text": "Requests spike suddenly. That same bookshelf overflows under burst traffic."}]},
                    ]
                },
                max_retries=1,
            )

    def test_ungrounded_dramatic_stats_and_speculative_predictions_blocked(self) -> None:
        source = "Ollama defaults to 4k context under 24 GiB VRAM and 32k context between 24 and 48 GiB VRAM."
        bad_text = "Users saw +2400% growth and saved $5,000/mo with a 26x faster loop."
        stats = find_ungrounded_dramatic_stats(bad_text, source)
        self.assertTrue(any("2400%" in s for s in stats), stats)
        self.assertTrue(any("5,000" in s for s in stats), stats)
        self.assertTrue(any("26x" in s.lower() for s in stats), stats)

        good_text = "Between 24 and 48 GiB VRAM, the default is 32k context."
        self.assertEqual(find_ungrounded_dramatic_stats(good_text, source), [])

        story = {"chapters": [{"chapter_title": "Act 1", "beats": [{"spoken_text": bad_text}]}]}
        with patch("worker.longform_director._call_llm_with_retry", return_value=Review(issues=[])):
            issues = collect_review_issues(story, source)
        self.assertTrue(any(f.severity == "critical" and "dramatic stat" in f.problem.lower() for f in issues))

        with patch("worker.longform_director._call_llm_with_retry", return_value=Review(issues=[])):
            with self.assertRaisesRegex(ValueError, "dramatic stat"):
                review_story(story, source)

        # Visual.validate catches currency/multiplier/signed percent absent from quote
        v = Visual(
            kind="metric",
            basis="source",
            quote=source,
            concept="Cost Impact",
            objective="Check metric grounding for dramatic claims.",
            rows=[
                Detail(label="Savings", detail="$5,000/mo"),
                Detail(label="Latency", detail="26x faster"),
            ],
        )
        with self.assertRaises(ValueError):
            validate_visual(v, {"spoken_text": bad_text}, source)

        # Act 5 speculative AI prediction flagged in lint & retention audit
        lint_issues = lint_conversational_chapter(
            [{"spoken_text": "In five years AI will replace all developers anyway, though it doesn't help today.", "delivery_style": "measured direct calm investigative engineering tone"}],
            act_index=4,
            total_acts=6,
            source_text=source,
        )
        self.assertTrue(any(i.startswith("speculative_roadmap_prediction:") for i in lint_issues), lint_issues)

        audit = audit_retention_structure(
            {
                "chapters": [
                    {"beats": [{"spoken_text": "Your server OOMs today. By the end you'll run the exact fix."}]},
                    {"beats": [{"spoken_text": "Real workflow scenario."}]},
                    {"beats": [{"spoken_text": "Mechanism step."}]},
                    {"beats": [{"spoken_text": "Run ollama serve --ctx-size 32768."}]},
                    {"beats": [{"spoken_text": "In five years it will replace all developers."}]},
                    {"beats": [{"spoken_text": "Run the two-minute check today."}]},
                ]
            },
            source_text="",
        )
        self.assertFalse(audit["ok"])
        self.assertTrue(audit["speculative_predictions"])

    def test_pr22_router_and_heading_invariants_preserved(self) -> None:
        src = (ROOT / "worker" / "longform_director.py").read_text(encoding="utf-8")
        self.assertIn('if "gemini quota is used up" in low:', src)
        self.assertIn("if attempts >= 2 and budget < 3", src)
        self.assertIn('@field_validator("label", mode="before")', src)


if __name__ == "__main__":
    unittest.main()
