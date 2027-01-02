"""Unit tests for the av==18.1.1 pin and reliability fixes (PR: fix/av-pin-and-reliability)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent


def _install_optional_stubs() -> None:
    import sys

    if "dotenv" not in sys.modules:
        m = types.ModuleType("dotenv")
        m.load_dotenv = lambda *a, **k: None
        sys.modules["dotenv"] = m
    if "requests" not in sys.modules:
        m = types.ModuleType("requests")
        m.RequestException = Exception
        m.Timeout = type("Timeout", (TimeoutError,), {})
        m.ConnectionError = type("ConnectionError", (ConnectionError,), {})
        m.Response = object
        m.get = lambda *a, **k: None
        m.post = lambda *a, **k: None
        sys.modules["requests"] = m
    if "playwright" not in sys.modules:
        pw = types.ModuleType("playwright")
        pw_sync = types.ModuleType("playwright.sync_api")
        pw_sync.sync_playwright = None
        pw.sync_api = pw_sync
        sys.modules["playwright"] = pw
        sys.modules["playwright.sync_api"] = pw_sync
    if "yaml" not in sys.modules:
        m = types.ModuleType("yaml")
        m.safe_load = lambda *a, **k: {}
        sys.modules["yaml"] = m
    if "google" not in sys.modules:
        g = types.ModuleType("google")
        gg = types.ModuleType("google.genai")
        gg.Client = object
        gg.types = types.SimpleNamespace(
            GenerateContentConfig=lambda **kw: kw,
            ThinkingConfig=lambda **kw: kw,
        )
        g.genai = gg
        sys.modules["google"] = g
        sys.modules["google.genai"] = gg


class TestRequirementsPins(unittest.TestCase):
    def test_av_and_faster_whisper_pinned(self):
        text = (ROOT / "worker" / "requirements.txt").read_text(encoding="utf-8")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
        self.assertIn("av==18.1.1", lines, "worker/requirements.txt must pin av==18.1.1 (<19)")
        self.assertIn("faster-whisper==1.2.1", lines, "worker/requirements.txt must pin faster-whisper==1.2.1")
        for ln in lines:
            if re.match(r"^av([=<>!~]|$)", ln, re.I):
                m = re.match(r"^av==(\d+)\.", ln)
                self.assertIsNotNone(m, f"av must be strictly pinned: {ln}")
                self.assertLess(int(m.group(1)), 19, f"av major must stay < 19: {ln}")

    def test_workflows_wire_optional_groq_secret_and_zero_schedules(self):
        wf_dir = ROOT / ".github" / "workflows"
        for wf in sorted(wf_dir.glob("*.yml")):
            body = wf.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"^\s*schedule\s*:", body, re.M), f"Disallowed schedule: in {wf}")
        self.assertIn("GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}", (wf_dir / "render-longform.yml").read_text(encoding="utf-8"))
        self.assertIn("GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}", (wf_dir / "render-job.yml").read_text(encoding="utf-8"))


class TestFactEvidenceMerge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_optional_stubs()
        import sys
        cls._added_stubs = []
        for mod_name in ("worker.config", "worker.compile_micro_beats", "worker.ingest", "worker.longform_audio", "worker.longform_director", "worker.longform_qa", "worker.longform_renderer", "worker.longform_illustrations", "worker.longform_recovery", "worker.longform_resilience", "worker.longform_motion"):
            if mod_name not in sys.modules:
                stub = types.ModuleType(mod_name)
                stub.__dict__.update({
                    "compile_micro_beats": None, "validate_micro_beats": None,
                    "ROOT_DIR": ROOT, "get_genai_client": None, "get_supabase_admin": None, "update_job_status": None,
                    "ingest_job_source": None, "mix_longform_master_audio": None,
                    "direct_longform_storyboard": None, "synthesize_longform_chapters_audio": None,
                    "build_full_arc_contact_sheet": None, "run_gemini_vision_qa": None, "run_pixel_motion_gate": None, "verify_audio_true_peak": None,
                    "capture_evidence_screenshot": None, "enforce_supabase_size_limit": None,
                    "illustrated_shots": None, "repeated_lines": None,
                    "explain_failure": None, "job_fingerprint": None, "motion_needs_repair": None,
                    "record_failure": None, "reuse_prepared": None, "stage_asset": None, "still_or_broken_motion": None,
                    "assert_no_storyboard_corruption": None, "check_source_script": None, "read_source_evidence": None,
                    "extract_frames": None, "longform_motion": None, "probe_duration": None,
                    "reset_router_state": lambda: None,
                    "save_stage_checkpoint": lambda *a, **k: None,
                    "write_checkpoint": lambda *a, **k: None,
                    "reusable_prep": lambda *a, **k: False,
                })
                sys.modules[mod_name] = stub
                cls._added_stubs.append(mod_name)
        from worker import longform_pipeline
        cls.lp = longform_pipeline

    @classmethod
    def tearDownClass(cls):
        import sys
        for mod_name in getattr(cls, "_added_stubs", ()):
            sys.modules.pop(mod_name, None)
        sys.modules.pop("worker.longform_pipeline", None)

    def test_google_news_excerpt_falls_back_to_source(self):
        src = "Ollama defaults to 4096 tokens on GPUs with under 24 GiB VRAM. Run ollama ps to inspect the split."
        self.assertEqual(self.lp.build_fact_evidence(src, "Google News"), src)
        self.assertEqual(self.lp.build_fact_evidence(src, "  google news  "), src)
        self.assertEqual(self.lp.build_fact_evidence(src, "Short snippet under 120 chars."), src)
        self.assertEqual(self.lp.build_fact_evidence(src, ""), src)

    def test_valid_excerpt_merges_with_original_source(self):
        src = "Ollama defaults to 4096 tokens on GPUs under 24 GiB VRAM. Set OLLAMA_CONTEXT_LENGTH=64000 to override."
        exc = (
            "Official release notes confirm KV cache memory scales linearly with context window length "
            "and recommend verifying GPU vs CPU offloading using ollama ps after updating the environment variable."
        )
        merged = self.lp.build_fact_evidence(src, exc)
        self.assertIn(src, merged)
        self.assertIn(exc, merged)

    def test_true_peak_only_failure_detection(self):
        self.assertTrue(self.lp._is_true_peak_only_failure({
            "pass": False,
            "issues": ["Audio true-peak -0.45 dBFS exceeds -1.0 dBFS limit."],
        }))
        self.assertFalse(self.lp._is_true_peak_only_failure({
            "pass": False,
            "issues": ["No valid EBU R128 summary"],
        }))
        self.assertFalse(self.lp._is_true_peak_only_failure({
            "pass": False,
            "issues": [
                "Audio true-peak -0.45 dBFS exceeds -1.0 dBFS limit.",
                "BGM stem RMS -49.00 dBFS <= -45.0 dBFS threshold (inaudible BGM).",
            ],
        }))


class TestShortMetadataFallback(unittest.TestCase):
    def test_fallback_metadata_clean_and_valid(self):
        from worker.main import build_fallback_youtube_metadata

        meta = build_fallback_youtube_metadata(
            script_text="Git bisect finds the exact commit that broke your tests in seconds using binary search.",
            instructions="Explain git bisect #devtools #shorts",
            topic_hint="Find broken commits fast with #git #coding #devops",
        )
        self.assertNotIn("#", meta["title"])
        self.assertLessEqual(len(meta["title"]), 65)
        self.assertEqual(len(meta["tags"]), 5)
        self.assertIn("#Shorts", meta["description"])
        self.assertTrue(meta["pinned_comment"])

    def test_process_render_job_preserves_short_on_metadata_failure(self):
        import sys
        import types
        from unittest import mock

        _install_optional_stubs()
        recorded_statuses = []

        class _FakeExec:
            def __init__(self, data):
                self.data = data

            def execute(self):
                return types.SimpleNamespace(data=self.data)

        class _FakeQuery:
            def __init__(self, data):
                self._data = data

            def select(self, *a, **k):
                return self

            def eq(self, *a, **k):
                return self

            def single(self):
                return _FakeExec(self._data)

            def maybe_single(self):
                return _FakeExec(self._data)

            def update(self, *a, **k):
                return self

        job_row = {
            "id": "job-12345678",
            "status": "queued",
            "publish_mode": "auto_public",
            "source_text": "Ollama context length tutorial.",
            "instructions": "Explain ollama ps",
            "title": "Ollama Context Limit #shorts",
            "storyboard_json": {"meta": {"qa_report": {"passed": True, "score": 98}}},
        }

        class _FakeSb:
            def table(self, name):
                return _FakeQuery(job_row)

        def _fake_update_status(sb, job_id, status=None, progress_percent=None, step_log="", error_message=None, extra=None):
            recorded_statuses.append({"status": status, "progress_percent": progress_percent, "step_log": step_log, "extra": extra})

        fake_script = types.SimpleNamespace(spoken_narration="Run ollama ps to check your VRAM split and context length.", narration_beats=[])
        fake_companion = types.SimpleNamespace(
            begin=lambda s: s,
            prepare=lambda *a, **k: None,
            rendered=lambda ok: None,
            state={"url": "", "social": ""},
        )
        uploaded = []

        fake_modules = {
            "worker.config": types.SimpleNamespace(
                get_supabase_admin=lambda: _FakeSb(),
                get_channel_watermark=lambda *a, **k: "",
                get_genai_client=lambda: object(),
                update_job_status=_fake_update_status,
            ),
            "worker.director_agent": types.SimpleNamespace(
                extract_word_timestamps=lambda *a, **k: Path("/tmp/ts.json"),
                pass1_generate_script=lambda *a, **k: fake_script,
                pass2_direct_storyboard=lambda *a, **k: {"meta": {}},
                synthesize_and_clean_audio=lambda *a, **k: Path("/tmp/a.mp3"),
            ),
            "worker.ingest": types.SimpleNamespace(ingest_job_source=lambda *a, **k: "Ollama context length source"),
            "worker.render_pipeline": types.SimpleNamespace(
                compile_qa_and_render=lambda *a, **k: {
                    "video_storage_path": "job-12345678/video.mp4",
                    "video_public_url": "https://example.com/v.mp4",
                    "thumbnail_public_url": "https://example.com/t.jpg",
                    "local_mp4": Path("/tmp/v.mp4"),
                }
            ),
            "worker.youtube_strategist": types.SimpleNamespace(
                generate_youtube_strategy=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Simulated Gemini 429 metadata failure"))
            ),
            "worker.youtube_uploader": types.SimpleNamespace(
                upload_job_to_youtube=lambda *a, **k: uploaded.append(True)
            ),
            "worker.companion": types.SimpleNamespace(
                Companion=lambda sb, job: fake_companion,
                description=lambda d, u: d,
            ),
        }

        with mock.patch.dict(sys.modules, fake_modules):
            from worker import main as worker_main
            with (
                mock.patch.object(worker_main, "get_supabase_admin", return_value=_FakeSb()),
                mock.patch.object(worker_main, "update_job_status", side_effect=_fake_update_status),
            ):
                worker_main.process_render_job("job-12345678")

        self.assertEqual(uploaded, [], "Must NOT auto-upload when fallback metadata was used")
        final = recorded_statuses[-1]
        self.assertEqual(final["status"], "awaiting_review")
        self.assertNotEqual(final["status"], "failed")
        extra = final["extra"] or {}
        self.assertNotIn("#", extra["yt_title"])
        self.assertEqual(len(extra["yt_tags"]), 5)
        self.assertIn("#Shorts", extra["yt_description"])


class TestLLMRouterErrorSummaryAndSchemaRetry(unittest.TestCase):
    def setUp(self):
        _install_optional_stubs()
        from worker import llm_router
        self.lr = llm_router
        self.lr.reset_router_state()

    def tearDown(self):
        self.lr.reset_router_state()

    def test_error_summary_does_not_mislabel_mixed_failures_as_quota(self):
        counts = self.lr.summarize_failure_breakdown([
            "gemini-4-hydrogen: 429_rate_or_quota (limit exceeded)",
            "gemini-3.8-flash: 503_transient (high demand)",
            "gemini-3.6-flash: timeout (request timed out)",
            "gemini-3.1-flash-lite: ValidationError 1 validation error for SourceAct",
        ])
        self.assertEqual(counts, {"429": 1, "503": 1, "timeout": 1, "validation": 1, "other": 0})

        class FakeClient:
            class interactions:
                calls = 0

                @staticmethod
                def create(**kwargs):
                    FakeClient.interactions.calls += 1
                    if FakeClient.interactions.calls == 1:
                        raise RuntimeError("429 RESOURCE_EXHAUSTED quota")
                    if FakeClient.interactions.calls == 2:
                        raise RuntimeError("503 Service Unavailable")
                    raise TimeoutError("request timed out")

        with mock.patch.dict(os.environ, {"LLM_BACKOFF_SCALE": "0.0", "GROQ_API_KEY": ""}, clear=False):
            with mock.patch.object(self.lr, "get_role_cascade", return_value=["m1", "m2", "m3"]):
                with self.assertRaises(RuntimeError) as ctx:
                    self.lr.call_with_fallback(
                        role="story_writer",
                        system_instruction="sys",
                        user_input="usr",
                        client=FakeClient(),
                        sleep_fn=lambda _: None,
                    )
        msg = str(ctx.exception)
        self.assertNotIn("Gemini quota is used up", msg)
        self.assertIn("429=1", msg)
        self.assertIn("503=1", msg)
        self.assertIn("timeout=1", msg)

    def test_schema_correction_retry_recovers_same_model(self):
        class MiniSchema(BaseModel):
            title: str
            items: list[str] = Field(min_length=2)

        class FakeResp:
            def __init__(self, text):
                self.output_text = text

        calls = []

        class FakeClient:
            class interactions:
                @staticmethod
                def create(**kwargs):
                    calls.append(kwargs.get("input", ""))
                    if len(calls) == 1:
                        return FakeResp('{"title":"Ok","items":["only-one"]}')
                    return FakeResp('{"title":"Ok","items":["one","two"]}')

        with mock.patch.dict(os.environ, {"LLM_BACKOFF_SCALE": "0.0"}, clear=False):
            with mock.patch.object(self.lr, "get_role_cascade", return_value=["m1", "m2"]):
                res = self.lr.call_with_fallback(
                    role="story_writer",
                    system_instruction="sys",
                    user_input="generate json",
                    schema_cls=MiniSchema,
                    client=FakeClient(),
                    sleep_fn=lambda _: None,
                )
        self.assertEqual(res.items, ["one", "two"])
        self.assertEqual(len(calls), 2)
        self.assertIn("Validation error:", calls[1])


class TestEdgeTtsRetryAndLimiterRemux(unittest.TestCase):
    def test_edge_tts_retries_with_exponential_backoff(self):
        import sys
        _install_optional_stubs()
        cfg_stub = types.SimpleNamespace(
            ROOT_DIR=ROOT,
            SKILL_DIR=ROOT / "skills",
            get_fast_model=lambda: "gemini-3.5-flash-lite",
            get_primary_model=lambda: "gemini-4-hydrogen",
            get_supabase_admin=lambda: None,
        )
        as_stub = types.SimpleNamespace(align_timestamps_to_script=lambda a, b: a)
        sa_stub = types.SimpleNamespace(BespokeStoryboard=object, generate_bespoke_scenes=None, generate_swiss_storyboard=None)
        with mock.patch.dict(sys.modules, {"config": cfg_stub, "audio_sync": as_stub, "scene_artist": sa_stub}):
            from worker import director_agent as da

        attempts = []
        sleeps = []

        def flaky(text, out_mp3, voice, rate):
            attempts.append(voice)
            if len(attempts) < 3:
                raise ConnectionError("WebSocket closed")

        da._run_edge_tts_with_retry(
            "hello world", Path("/tmp/fake.mp3"), "en-US-AndrewMultilingualNeural", "+0%",
            attempts=3, base_delay_sec=1.5, runner=flaky, sleep_fn=sleeps.append,
        )
        self.assertEqual(len(attempts), 3)
        self.assertEqual(sleeps, [1.5, 3.0])

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed on runner")
    def test_remux_audio_with_limiter_keeps_true_peak_safe(self):
        _install_optional_stubs()
        from worker import longform_pipeline as lp

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            loud_wav = tdir / "loud.wav"
            mp4 = tdir / "sample.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=black:s=160x90:d=1.5:r=24",
                    "-f", "lavfi", "-i", "sine=frequency=1000:duration=1.5",
                    "-af", "volume=4dB",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k",
                    str(mp4),
                ],
                check=True,
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-f", "lavfi", "-i", "sine=frequency=1000:duration=1.5",
                    "-af", "volume=4dB",
                    str(loud_wav),
                ],
                check=True,
            )
            lp.remux_audio_with_limiter(mp4, loud_wav, limit=0.631)
            res = subprocess.run(
                ["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-map", "0:a:0", "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                capture_output=True, text=True, check=True,
            )
            peaks = re.findall(r"Peak:\s+(-?[0-9.]+) dBFS", res.stderr)
            self.assertTrue(peaks)
            self.assertLessEqual(float(peaks[-1]), -1.0, f"Peak stayed above -1.0 dBFS: {peaks[-1]}")


if __name__ == "__main__":
    unittest.main()
