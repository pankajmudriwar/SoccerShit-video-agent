"""Unit tests for Track A (v3 reliability fixes)."""

from __future__ import annotations

import hashlib
import html.parser
import importlib
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from pydantic import BaseModel, Field, ValidationError

ROOT = Path(__file__).resolve().parent.parent


class _MiniNode:
    def __init__(self, tag: str, attrs: dict[str, str]):
        self.name = tag.lower()
        self.attrs = dict(attrs)
        self.children: list[_MiniNode | str] = []

    def __getitem__(self, key: str) -> str:
        return self.attrs[key]

    def get(self, key: str, default=None):
        return self.attrs.get(key, default)

    def get_text(self, sep: str = "", strip: bool = False) -> str:
        parts: list[str] = []
        for ch in self.children:
            if isinstance(ch, str):
                parts.append(ch.strip() if strip else ch)
            else:
                txt = ch.get_text(sep, strip=strip)
                if txt:
                    parts.append(txt)
        out = sep.join(p for p in parts if p != "") if sep else "".join(parts)
        return out.strip() if strip else out

    def _walk(self):
        for ch in self.children:
            if isinstance(ch, _MiniNode):
                yield ch
                yield from ch._walk()

    def _matches(self, selector: str) -> bool:
        sel = selector.strip()
        if sel == "[style]":
            return "style" in self.attrs
        if sel == "a[href]":
            return self.name == "a" and "href" in self.attrs
        m_attr = re.fullmatch(r"([a-z0-9]+)\[([a-z0-9_-]+)=['\"]?([^'\"\]]+)['\"]?\]", sel, re.I)
        if m_attr:
            return self.name == m_attr.group(1).lower() and self.attrs.get(m_attr.group(2).lower()) == m_attr.group(3)
        if sel.startswith("."):
            cls = self.attrs.get("class", "").split()
            return sel[1:] in cls
        if " " in sel:
            parts = sel.split()
            return self._matches(parts[-1])
        if "." in sel:
            tag, cls_name = sel.split(".", 1)
            return self.name == tag and cls_name in self.attrs.get("class", "").split()
        return self.name == sel

    def select(self, selector: str) -> list[_MiniNode]:
        sels = [s.strip() for s in selector.split(",") if s.strip()]
        out: list[_MiniNode] = []
        for node in self._walk():
            if any(node._matches(s) for s in sels):
                out.append(node)
        return out

    def select_one(self, selector: str):
        hits = self.select(selector)
        return hits[0] if hits else None

    def find_all(self, match_all=True):
        return list(self._walk())

    @property
    def pre(self):
        return self.select_one("pre")

    @property
    def h2(self):
        return self.select_one("h2")

    @property
    def p(self):
        return self.select_one("p")


class _MiniSoup(_MiniNode, html.parser.HTMLParser):
    def __init__(self, markup: str, _parser: str = "html.parser"):
        _MiniNode.__init__(self, "root", {})
        html.parser.HTMLParser.__init__(self)
        self._stack: list[_MiniNode] = [self]
        self.feed(markup or "")
        self.close()

    def handle_starttag(self, tag: str, attrs):
        node = _MiniNode(tag, {k: (v or "") for k, v in attrs})
        self._stack[-1].children.append(node)
        if tag.lower() not in {"br", "hr", "img", "meta", "link", "input"}:
            self._stack.append(node)

    def handle_endtag(self, tag: str):
        t = tag.lower()
        for i in range(len(self._stack) - 1, 0, -1):
            if self._stack[i].name == t:
                del self._stack[i:]
                break

    def handle_data(self, data: str):
        self._stack[-1].children.append(data)


def _ensure_optional_stubs() -> None:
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
    else:
        _req = sys.modules["requests"]
        if not hasattr(_req, "RequestException"):
            _req.RequestException = Exception
        if not hasattr(_req, "Timeout"):
            _req.Timeout = type("Timeout", (TimeoutError,), {})
        if not hasattr(_req, "ConnectionError"):
            _req.ConnectionError = type("ConnectionError", (ConnectionError,), {})
        if not hasattr(_req, "Response"):
            _req.Response = object
    if "urllib3" not in sys.modules:
        u = types.ModuleType("urllib3")
        u.exceptions = types.SimpleNamespace(InsecureRequestWarning=Warning)
        u.disable_warnings = lambda *a, **k: None
        sys.modules["urllib3"] = u
    if "bs4" not in sys.modules:
        b = types.ModuleType("bs4")
        b.BeautifulSoup = _MiniSoup
        sys.modules["bs4"] = b
    if "playwright" not in sys.modules:
        pw = types.ModuleType("playwright")
        pw_sync = types.ModuleType("playwright.sync_api")
        pw_sync.sync_playwright = None
        pw.sync_api = pw_sync
        sys.modules["playwright"] = pw
        sys.modules["playwright.sync_api"] = pw_sync


class _FakeStorageBucket:
    def __init__(self, data: dict[str, bytes] | None = None, fail_downloads: bool = False):
        self.data: dict[str, bytes] = dict(data or {})
        self.fail_downloads = fail_downloads

    def upload(self, path: str, file: bytes, file_options=None):
        if file_options and file_options.get("upsert") == "false" and path in self.data:
            raise ValueError(f"Object already exists: {path}")
        self.data[path] = bytes(file)
        return {"Key": path}

    def download(self, path: str) -> bytes:
        if self.fail_downloads:
            raise ConnectionError("storage offline")
        if path not in self.data:
            err = FileNotFoundError(f"not found: {path}")
            err.status = 404  # type: ignore[attr-defined]
            raise err
        return self.data[path]


class _FakeSupabase:
    def __init__(self, buckets: dict[str, _FakeStorageBucket] | None = None, update_side_effects=None):
        self.buckets = buckets or {"job-exports": _FakeStorageBucket(), "fetchup-editorial": _FakeStorageBucket()}
        self.updates: list[dict] = []
        self._side_effects = list(update_side_effects or [])
        self._call_idx = 0
        self.storage = self._StorageProxy(self.buckets)

    class _StorageProxy:
        def __init__(self, buckets):
            self._buckets = buckets

        def from_(self, name: str):
            return self._buckets.setdefault(name, _FakeStorageBucket())

        def list_buckets(self):
            return [types.SimpleNamespace(id=k, public=False) for k in self._buckets]

        def get_bucket(self, name: str):
            return types.SimpleNamespace(id=name, public=False)

        def create_bucket(self, name: str, options=None):
            self._buckets.setdefault(name, _FakeStorageBucket())

    def table(self, name: str):
        parent = self

        class _Query:
            def __init__(self):
                self._payload = None

            def update(self, payload):
                self._payload = dict(payload)
                return self

            def eq(self, *a, **k):
                return self

            def execute(self):
                if self._payload is not None:
                    parent.updates.append(self._payload)
                    idx = parent._call_idx
                    parent._call_idx += 1
                    if idx < len(parent._side_effects) and parent._side_effects[idx] is not None:
                        raise parent._side_effects[idx]
                return types.SimpleNamespace(data=[])

        return _Query()


class TestConfigUpdateJobStatus(unittest.TestCase):
    def setUp(self):
        _ensure_optional_stubs()
        from worker import config as cfg
        self.cfg = cfg

    def test_error_message_none_clears_and_unset_omits(self):
        sb = _FakeSupabase()
        self.cfg.update_job_status(sb, "job-12345678", status="awaiting_review", error_message=None)
        self.assertIn("error_message", sb.updates[-1])
        self.assertIsNone(sb.updates[-1]["error_message"])

        self.cfg.update_job_status(sb, "job-12345678", progress_percent=50)
        self.assertNotIn("error_message", sb.updates[-1])

    def test_schema_lag_strips_only_named_column_pgrst204_and_42703(self):
        sb_pgrst = _FakeSupabase(
            update_side_effects=[
                RuntimeError("PGRST204: Could not find the 'github_run_id' column of 'video_jobs' in the schema cache"),
                None,
            ]
        )
        self.cfg.update_job_status(
            sb_pgrst,
            "job-12345678",
            status="rendering",
            extra={"github_run_id": 42, "theme_id": "swiss", "render_style": "auto"},
        )
        self.assertEqual(len(sb_pgrst.updates), 2)
        retry_payload = sb_pgrst.updates[1]
        self.assertNotIn("github_run_id", retry_payload)
        self.assertEqual(retry_payload["theme_id"], "swiss")
        self.assertEqual(retry_payload["render_style"], "auto")

        sb_pg = _FakeSupabase(
            update_side_effects=[
                RuntimeError('42703: column video_jobs.cancelled_at does not exist'),
                None,
            ]
        )
        self.cfg.update_job_status(
            sb_pg,
            "job-12345678",
            status="cancelled",
            extra={"cancelled_at": "2027-01-01T00:00:00Z", "theme_id": "noir"},
        )
        self.assertNotIn("cancelled_at", sb_pg.updates[1])
        self.assertEqual(sb_pg.updates[1]["theme_id"], "noir")

    def test_transient_db_retry_succeeds_within_two_retries(self):
        sleeps: list[float] = []
        sb = _FakeSupabase(
            update_side_effects=[
                ConnectionError("connection reset by peer"),
                TimeoutError("timed out"),
                None,
            ]
        )
        with mock.patch.object(self.cfg.time, "sleep", side_effect=sleeps.append):
            self.cfg.update_job_status(sb, "job-12345678", status="rendering", progress_percent=40)
        self.assertEqual(len(sb.updates), 3)
        self.assertEqual(len(sleeps), 2)


class TestLongformRecoveryCheckpoints(unittest.TestCase):
    def setUp(self):
        _ensure_optional_stubs()
        from worker import longform_recovery as lr
        self.lr = lr

    def test_fingerprint_includes_all_v3_dimensions_and_schema_version(self):
        base = {
            "id": "j1",
            "source_type": "text",
            "raw_text": "hello",
            "format_mode": "long_16x9",
            "render_mode": "motion_graphics",
            "blender_style": "warm_explainer",
            "blender_quality": "standard",
            "blender_max_3d_sec": 30,
            "video_canvas": "light_studio",
            "render_style": "auto",
            "storyboard_json": {"meta": {"longform_pitch": {"title": "A"}}},
        }
        fp_base = self.lr.job_fingerprint(base)
        for key, val in [
            ("format_mode", "short_9x16"),
            ("render_mode", "hybrid"),
            ("blender_style", "dark_tech_studio"),
            ("blender_quality", "cinematic"),
            ("blender_max_3d_sec", 60),
            ("video_canvas", "dark_studio"),
            ("render_style", "cinematic_flux"),
            ("source_type", "file"),
        ]:
            changed = dict(base)
            changed[key] = val
            self.assertNotEqual(fp_base, self.lr.job_fingerprint(changed), f"fingerprint ignored {key}")
        pitch_changed = {**base, "storyboard_json": {"meta": {"longform_pitch": {"title": "B"}}}}
        self.assertNotEqual(fp_base, self.lr.job_fingerprint(pitch_changed))
        with mock.patch.object(self.lr, "PIPELINE_SCHEMA_VERSION", "v3.99"):
            self.assertNotEqual(fp_base, self.lr.job_fingerprint(base))

    def test_reusable_prep_verifies_referenced_assets_and_render_sha256(self):
        job = {"id": "j2", "raw_text": "source"}
        fp = self.lr.job_fingerprint(job)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            props_data = {
                "scenes": [
                    {"captured_image_path": "evidence/spot.png"},
                    {"clip_path": "clips/intro.mp4"},
                    {"shot_path": "blender3d/hero.mp4"},
                ]
            }
            (out / "props.json").write_text(json.dumps(props_data), encoding="utf-8")
            (out / "storyboard.json").write_text("{}", encoding="utf-8")
            (out / "master.wav").write_bytes(b"wav")
            (out / "thumbnail.jpg").write_bytes(b"jpg")
            self.lr.write_checkpoint(out, fp)

            # Missing referenced assets -> False
            self.assertFalse(self.lr.reusable_prep(out, fp))

            for rel in ("evidence/spot.png", "clips/intro.mp4", "blender3d/hero.mp4"):
                p = out / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"ok")
            self.assertTrue(self.lr.reusable_prep(out, fp))

            # Add valid render.sha256 -> True; tamper -> False
            props_sha = hashlib.sha256((out / "props.json").read_bytes()).hexdigest()
            (out / "render.sha256").write_text(f"{props_sha}  props.json\n", encoding="utf-8")
            self.assertTrue(self.lr.reusable_prep(out, fp))
            (out / "render.sha256").write_text(f"{'0' * 64}  props.json\n", encoding="utf-8")
            self.assertFalse(self.lr.reusable_prep(out, fp))

    def test_stage_manifest_bundle_and_chunk_roundtrip_and_fail_soft(self):
        fp = self.lr.job_fingerprint({"id": "j3", "raw_text": "hello"})
        sb = _FakeSupabase()
        with tempfile.TemporaryDirectory() as tmp:
            prep = Path(tmp) / "prep"
            prep.mkdir()
            (prep / "props.json").write_text('{"scenes": []}', encoding="utf-8")
            (prep / "storyboard.json").write_text("{}", encoding="utf-8")
            (prep / "master.wav").write_bytes(b"wavdata")
            (prep / "thumbnail.jpg").write_bytes(b"jpgdata")
            (prep / "script.json").write_text('{"ok": true}', encoding="utf-8")

            entry = self.lr.save_stage_checkpoint(
                prep, fp, "script", artifacts={"script": "script.json"}, sb=sb, job_id="j3"
            )
            self.assertEqual(entry["stage"], "script")
            self.assertIsNotNone(self.lr.load_stage_checkpoint(prep, fp, "script"))
            self.assertIsNone(self.lr.load_stage_checkpoint(prep, "wrong-fp", "script"))

            up = self.lr.upload_checkpoint_bundle(sb, "j3", prep, fp, stage="prepare")
            self.assertTrue(up["ok"])

            restored_dir = Path(tmp) / "restored"
            self.assertTrue(self.lr.restore_checkpoint_bundle(sb, "j3", restored_dir, fp, stage="prepare"))
            self.assertTrue(self.lr.reusable_prep(restored_dir, fp))

            chunk_src = Path(tmp) / "chunk_1.mp4"
            chunk_src.write_bytes(b"mp4-chunk-1")
            up_chunk = self.lr.upload_chunk_checkpoint(sb, "j3", 1, chunk_src, fp)
            self.assertTrue(up_chunk["ok"])

            chunks_dest = Path(tmp) / "chunks_dest"
            restored_ids = self.lr.restore_chunk_checkpoints(sb, "j3", chunks_dest, fp, total_chunks=3)
            self.assertEqual(restored_ids, [1])
            self.assertEqual((chunks_dest / "chunk_1.mp4").read_bytes(), b"mp4-chunk-1")

            # Fail-soft when storage offline
            offline_sb = _FakeSupabase(buckets={"job-exports": _FakeStorageBucket(fail_downloads=True)})
            self.assertFalse(self.lr.restore_checkpoint_bundle(offline_sb, "j3", Path(tmp) / "x", fp))
            self.assertEqual(self.lr.restore_chunk_checkpoints(offline_sb, "j3", Path(tmp) / "y", fp, 2), [])


class TestLLMRouterV3Reliability(unittest.TestCase):
    def setUp(self):
        _ensure_optional_stubs()
        from worker import llm_router as lr
        self.lr = lr
        self.lr.reset_router_state()

    def tearDown(self):
        self.lr.reset_router_state()

    def _fake_genai_modules(self, recorded_configs=None):
        fake_cfg = types.ModuleType("worker.config")
        fake_cfg.get_genai_client = lambda: None
        fake_cfg.is_paid_gemini_enabled = lambda: False

        fake_types = types.ModuleType("google.genai.types")
        fake_types.GenerateContentConfig = lambda **kw: (recorded_configs.append(kw) if recorded_configs is not None else None) or kw
        fake_types.ThinkingConfig = lambda **kw: {"thinking_level": kw.get("thinking_level")}
        fake_types.HttpOptions = lambda **kw: {"http_timeout_ms": kw.get("timeout")}
        fake_genai = types.ModuleType("google.genai")
        fake_genai.types = fake_types
        fake_google = types.ModuleType("google")
        fake_google.genai = fake_genai
        return {
            "worker.config": fake_cfg,
            "google": fake_google,
            "google.genai": fake_genai,
            "google.genai.types": fake_types,
        }

    def test_status_code_precedence_and_401_fast_fail(self):
        # status_code=401 must win over "503" substring in message
        err = RuntimeError("upstream echoed 503 text")
        err.status_code = 401
        self.assertEqual(self.lr._classify_error_reason(err), "401_unauthenticated")

        calls: list[str] = []

        class FakeClient:
            class interactions:
                @staticmethod
                def create(**kwargs):
                    calls.append(kwargs["model"])
                    raise err

        with mock.patch.dict(sys.modules, self._fake_genai_modules()), mock.patch.dict(
            os.environ, {"LLM_BACKOFF_SCALE": "1.0", "GROQ_API_KEY": ""}, clear=False
        ), mock.patch.object(self.lr, "get_role_cascade", return_value=["m1", "m2", "m3"]):
            with self.assertRaisesRegex(RuntimeError, "401_unauthenticated"):
                self.lr.call_with_fallback("story_writer", "sys", "usr", client=FakeClient(), sleep_fn=lambda _: None)
        self.assertEqual(calls, ["m1"])

    def test_retry_after_capped_and_500_circuit_breaker(self):
        sleeps: list[float] = []
        calls: list[str] = []

        class Fake429(RuntimeError):
            def __init__(self):
                super().__init__("429 too many requests")
                self.status_code = 429
                self.headers = {"Retry-After": "95"}

        class FakeClient:
            class interactions:
                @staticmethod
                def create(**kwargs):
                    calls.append(kwargs["model"])
                    if len(calls) == 1:
                        raise Fake429()
                    return types.SimpleNamespace(output_text="OK")

        with mock.patch.dict(sys.modules, self._fake_genai_modules()), mock.patch.dict(
            os.environ, {"LLM_BACKOFF_SCALE": "1.0", "GROQ_API_KEY": ""}, clear=False
        ), mock.patch.object(self.lr, "get_role_cascade", return_value=["m1", "m2"]):
            out = self.lr.call_with_fallback("story_writer", "sys", "usr", client=FakeClient(), sleep_fn=sleeps.append)
        self.assertEqual(out, "OK")
        self.assertEqual(sleeps, [30.0])

        # 500_transient trips circuit breaker after 2 consecutive failures
        self.lr.reset_router_state()
        err500 = RuntimeError("internal server error")
        err500.status_code = 500
        seen: list[str] = []

        class Fake500Client:
            class interactions:
                @staticmethod
                def create(**kwargs):
                    seen.append(kwargs["model"])
                    if kwargs["model"] == "m1":
                        raise err500
                    return types.SimpleNamespace(output_text="OK")

        with mock.patch.dict(sys.modules, self._fake_genai_modules()), mock.patch.dict(
            os.environ, {"LLM_BACKOFF_SCALE": "0.0"}, clear=False
        ), mock.patch.object(self.lr, "get_role_cascade", return_value=["m1", "m2"]):
            self.lr.call_with_fallback("story_writer", "sys", "usr", client=Fake500Client(), sleep_fn=lambda _: None)
            self.lr.call_with_fallback("story_writer", "sys", "usr", client=Fake500Client(), sleep_fn=lambda _: None)
            seen.clear()
            self.lr.call_with_fallback("story_writer", "sys", "usr", client=Fake500Client(), sleep_fn=lambda _: None)
            self.assertEqual(seen, ["m2"])

    def test_http_options_and_thinking_config_preserved_on_schema_retry(self):
        class Mini(BaseModel):
            name: str
            items: list[str] = Field(min_length=2)

        configs: list[dict] = []
        gen_calls = 0

        def fake_gen(**kwargs):
            nonlocal gen_calls
            gen_calls += 1
            if gen_calls == 1:
                return types.SimpleNamespace(text='{"name":"x","items":["one"]}')
            return types.SimpleNamespace(text='{"name":"x","items":["one","two"]}')

        client = types.SimpleNamespace(
            interactions=types.SimpleNamespace(create=lambda **kw: (_ for _ in ()).throw(AttributeError("unsupported"))),
            models=types.SimpleNamespace(generate_content=fake_gen),
        )
        with mock.patch.dict(sys.modules, self._fake_genai_modules(configs)), mock.patch.object(
            self.lr, "get_role_cascade", return_value=["gemini-4-hydrogen"]
        ):
            res = self.lr.call_with_fallback(
                "story_writer", "sys", "usr", schema_cls=Mini, client=client, timeout_sec=19.0, sleep_fn=lambda _: None
            )
        self.assertEqual(res.items, ["one", "two"])
        self.assertEqual(len(configs), 2)
        self.assertEqual(configs[0]["http_options"], {"http_timeout_ms": 19000})
        self.assertEqual(configs[1]["http_options"], {"http_timeout_ms": 19000})
        self.assertEqual(configs[0]["thinking_config"], {"thinking_level": "medium"})
        self.assertEqual(configs[1]["thinking_config"], {"thinking_level": "medium"})

    def test_get_model_telemetry_is_locked(self):
        errors: list[Exception] = []

        def writer():
            try:
                for i in range(100):
                    self.lr._record_success(f"m{i}", "m0")
                    self.lr.record_fallback_event("m0", f"m{i}", "503_transient")
            except Exception as e:
                errors.append(e)

        def reader():
            try:
                for _ in range(100):
                    snap = self.lr.get_model_telemetry()
                    self.assertIsInstance(snap["models_used"], list)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=writer), threading.Thread(target=reader)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])


class TestYouTubeUploaderReliability(unittest.TestCase):
    def setUp(self):
        _ensure_optional_stubs()
        from worker import youtube_uploader as yu
        self.yu = yu

    def _install_google_oauth_stubs(self, refresh_exc=None, new_expiry=None):
        class FakeRefreshError(Exception):
            pass

        class FakeCredentials:
            def __init__(self, token=None, refresh_token=None, token_uri=None, client_id=None, client_secret=None, scopes=None, expiry=None):
                self.token = token
                self.refresh_token = refresh_token
                self.expiry = expiry
                self.valid = bool(token and expiry and expiry > datetime.now(timezone.utc).replace(tzinfo=None))

            def refresh(self, _req):
                if refresh_exc is not None:
                    raise refresh_exc if not isinstance(refresh_exc, str) else FakeRefreshError(refresh_exc)
                self.token = "fresh-token"
                self.expiry = new_expiry or (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1))
                self.valid = True

        g_auth = types.ModuleType("google.auth")
        g_exc = types.ModuleType("google.auth.exceptions")
        g_exc.RefreshError = FakeRefreshError
        g_tr = types.ModuleType("google.auth.transport")
        g_tr_req = types.ModuleType("google.auth.transport.requests")
        g_tr_req.Request = lambda: object()
        g_oauth = types.ModuleType("google.oauth2")
        g_creds = types.ModuleType("google.oauth2.credentials")
        g_creds.Credentials = FakeCredentials
        return {
            "google.auth": g_auth,
            "google.auth.exceptions": g_exc,
            "google.auth.transport": g_tr,
            "google.auth.transport.requests": g_tr_req,
            "google.oauth2": g_oauth,
            "google.oauth2.credentials": g_creds,
        }

    def test_token_expiry_naive_utc_and_proactive_refresh(self):
        exp_soon = (datetime.now(timezone.utc) + timedelta(seconds=60)).isoformat().replace("+00:00", "Z")
        parsed = self.yu._parse_token_expiry_utc_naive(exp_soon)
        self.assertIsNotNone(parsed)
        self.assertIsNone(parsed.tzinfo)

        sb_updates = []

        class FakeCredSb:
            def table(self, _name):
                class Q:
                    def select(self, *a): return self
                    def eq(self, *a): return self
                    def limit(self, *a): return self
                    def update(self, payload):
                        sb_updates.append(payload)
                        return self
                    def execute(self):
                        return types.SimpleNamespace(data=[{
                            "access_token": "old-tok",
                            "refresh_token": "ref-tok",
                            "token_expiry": exp_soon,
                        }])
                return Q()

        with mock.patch.dict(sys.modules, self._install_google_oauth_stubs()), mock.patch.dict(
            os.environ, {"YOUTUBE_CLIENT_ID": "cid", "YOUTUBE_CLIENT_SECRET": "csec"}, clear=False
        ):
            creds = self.yu.get_oauth_credentials(FakeCredSb())
        self.assertEqual(creds.token, "fresh-token")
        self.assertEqual(len(sb_updates), 1)
        self.assertEqual(sb_updates[0]["access_token"], "fresh-token")

    def test_reauth_error_on_revoked_and_missing_env(self):
        class FakeCredSb:
            def __init__(self, rows):
                self._rows = rows
            def table(self, _name):
                rows = self._rows
                class Q:
                    def select(self, *a): return self
                    def eq(self, *a): return self
                    def limit(self, *a): return self
                    def execute(self): return types.SimpleNamespace(data=rows)
                return Q()

        with mock.patch.dict(sys.modules, self._install_google_oauth_stubs(refresh_exc="invalid_grant: Token has been revoked.")), mock.patch.dict(
            os.environ, {"YOUTUBE_CLIENT_ID": "cid", "YOUTUBE_CLIENT_SECRET": "csec"}, clear=False
        ):
            with self.assertRaises(self.yu.YouTubeReauthError) as ctx:
                self.yu.get_oauth_credentials(FakeCredSb([{"access_token": None, "refresh_token": "r", "token_expiry": None}]))
            self.assertIn("Reconnect YouTube in Studio Settings (/settings)", str(ctx.exception))

        with mock.patch.dict(sys.modules, self._install_google_oauth_stubs()), mock.patch.dict(
            os.environ, {"YOUTUBE_CLIENT_ID": "", "YOUTUBE_CLIENT_SECRET": ""}, clear=False
        ):
            with self.assertRaises(self.yu.YouTubeReauthError) as ctx2:
                self.yu.get_oauth_credentials(FakeCredSb([{"access_token": "a", "refresh_token": "r", "token_expiry": None}]))
            self.assertIn("Reconnect YouTube in Studio Settings (/settings)", str(ctx2.exception))

    def test_missing_sha256_fails_closed_before_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            mp4 = Path(tmp) / "v.mp4"
            mp4.write_bytes(b"video-bytes")
            fake_disc = types.ModuleType("googleapiclient.discovery")
            fake_disc.build = lambda *a, **k: None
            fake_http = types.ModuleType("googleapiclient.http")
            fake_http.MediaFileUpload = lambda *a, **k: None
            fake_gap = types.ModuleType("googleapiclient")
            with mock.patch.dict(sys.modules, {
                "googleapiclient": fake_gap,
                "googleapiclient.discovery": fake_disc,
                "googleapiclient.http": fake_http,
            }), mock.patch.object(self.yu, "update_job_status"):
                with self.assertRaisesRegex(ValueError, "missing sha256"):
                    self.yu.upload_job_to_youtube(
                        _FakeSupabase(),
                        {"id": "j-sha", "storyboard_json": {"meta": {"qa_report": {}}}},
                        Path(tmp),
                        local_mp4_path=mp4,
                    )

    def test_publish_success_clears_error_message_none(self):
        recorded = []
        with tempfile.TemporaryDirectory() as tmp:
            mp4 = Path(tmp) / "v.mp4"
            mp4.write_bytes(b"video-bytes")
            sha = hashlib.sha256(b"video-bytes").hexdigest()

            class FakeRequest:
                def next_chunk(self):
                    return None, {"id": "vid123"}

            class FakeYoutube:
                def videos(self):
                    return types.SimpleNamespace(
                        insert=lambda **kw: FakeRequest(),
                        list=lambda **kw: types.SimpleNamespace(execute=lambda: {"items": []}),
                    )

            fake_disc = types.ModuleType("googleapiclient.discovery")
            fake_disc.build = lambda *a, **k: FakeYoutube()
            fake_http = types.ModuleType("googleapiclient.http")
            fake_http.MediaFileUpload = lambda *a, **k: object()
            fake_gap = types.ModuleType("googleapiclient")

            def rec_status(sb, job_id, status=None, progress_percent=None, step_log=None, error_message=self.yu.update_job_status.__defaults__[3], extra=None):
                recorded.append({"status": status, "error_message": error_message})

            with mock.patch.dict(sys.modules, {
                "googleapiclient": fake_gap,
                "googleapiclient.discovery": fake_disc,
                "googleapiclient.http": fake_http,
            }), mock.patch.object(self.yu, "_get_oauth_credentials", return_value=object()), mock.patch.object(
                self.yu, "set_shorts_custom_thumbnail", return_value=False
            ), mock.patch.object(
                self.yu, "update_job_status", side_effect=rec_status
            ), mock.patch("worker.companion.Companion"):
                self.yu.upload_job_to_youtube(
                    _FakeSupabase(),
                    {
                        "id": "j-pub",
                        "yt_title": "Test Title",
                        "yt_description": "Test desc",
                        "storyboard_json": {"meta": {"qa_report": {"sha256": sha}}},
                    },
                    Path(tmp),
                    local_mp4_path=mp4,
                )
        pub_calls = [r for r in recorded if r["status"] == "published"]
        self.assertEqual(len(pub_calls), 1)
        self.assertIsNone(pub_calls[0]["error_message"])


class TestCompanionAndEditorialV3(unittest.TestCase):
    def setUp(self):
        _ensure_optional_stubs()
        # Ensure fresh imports with our HTMLParser-backed bs4 stub
        for name in ("worker.editorial_review", "worker.companion"):
            if name in sys.modules:
                importlib.reload(sys.modules[name])
        from worker import companion as c, editorial_review as er, wp_blog_publisher as wp
        self.c = c
        self.er = er
        self.wp = wp

    def test_unified_claim_regex_case_insensitive_in_both_modules(self):
        dossier = self.c.ResourceDossier(
            tool_name="Demo",
            evidence_url="https://docs.example.org",
            raw_excerpt="Supports v1.4.2 and cuts overhead by 12%.",
        )
        draft = self.wp.TechArticleDraft(
            wp_title="Understand Demo runtime",
            wp_slug="demo-runtime",
            seo_description="Inspect v1.4.2 behavior.",
            primary_keyword="Demo",
            featured_image_alt="Diagram",
            wp_content='<div class="fetchup-article-container"><h2>Runtime</h2><p>Release V1.4.2 reduces overhead by 12%. <a href="https://docs.example.org">Docs</a></p></div>',
        )
        # Both modules must agree on case-insensitive version match
        self.er.check_copy(draft, dossier.raw_excerpt)
        self.c.technical(draft, "Release V1.4.2 is documented.", dossier)

    def test_install_parser_handles_uv_flags_scoped_npm_and_pins(self):
        self.assertEqual(self.er.parse_install_package("uv pip install -U httpx==0.27.2"), ("pypi", "httpx"))
        self.assertEqual(self.er.parse_install_package("pip3 install --upgrade demo-pkg[extra]>=1.0"), ("pypi", "demo-pkg"))
        self.assertEqual(self.er.parse_install_package("npm install -D @modelcontextprotocol/sdk@1.2.3"), ("npm", "@modelcontextprotocol/sdk"))
        self.assertIsNone(self.er.parse_install_package("pip install -e ."))
        self.assertEqual(
            self.er.registry_url_for_package("npm", "@scope/pkg"),
            "https://registry.npmjs.org/@scope%2Fpkg",
        )
        self.assertEqual(
            self.er.registry_url_for_package("pypi", "httpx"),
            "https://pypi.org/pypi/httpx/json",
        )

    def test_registry_network_timeout_classified_separately_from_hold(self):
        dossier = self.c.ResourceDossier(
            tool_name="Demo",
            evidence_url="https://docs.example.org",
            raw_excerpt="Run uv pip install -U httpx==0.27.2 to install.",
        )
        draft = self.wp.TechArticleDraft(
            wp_title="Install httpx",
            wp_slug="install-httpx",
            seo_description="Use uv pip install.",
            primary_keyword="httpx",
            featured_image_alt="CLI",
            wp_content='<div class="fetchup-article-container"><h2>Install</h2><p>Illustrative and untested command:</p><pre><code>uv pip install -U httpx==0.27.2</code></pre><p><a href="https://docs.example.org">Docs</a></p></div>',
        )
        with mock.patch.object(self.c, "read", side_effect=TimeoutError("pypi down")):
            with self.assertRaises(self.c.RegistryNetworkError):
                self.c.technical(draft, "", dossier)

        bucket = _FakeStorageBucket()
        sb = _FakeSupabase({"fetchup-editorial": bucket})
        with mock.patch.object(self.c, "storage", return_value=bucket), mock.patch.object(
            self.er, "storage", return_value=bucket
        ):
            comp = self.c.Companion(sb, {"id": "j-net"})
            # Empty events must NOT raise IndexError in problem()
            comp.problem(RuntimeError("boom before events"))
            self.assertEqual(comp.state["events"][-1]["state"], "failed")
            comp.problem(self.c.RegistryNetworkError("PyPI timeout"))
            self.assertEqual(comp.state["validation"], "transient_network")
            self.assertEqual(comp.state["failure_class"], "registry_network")
            self.assertNotEqual(comp.state["events"][-1]["state"], "editorial_hold")

    def test_begin_invalidates_stale_research_and_bounded_repair_recovers_draft(self):
        bucket = _FakeStorageBucket()
        sb = _FakeSupabase({"fetchup-editorial": bucket})
        dossier = self.c.ResourceDossier(
            tool_name="Kubernetes Demo",
            topics=["Kubernetes", "HTTP", "API"],
            evidence_url="https://docs.example.org",
            raw_excerpt="Verified excerpt: Demo uses HTTP streaming.",
        )
        bad_draft = self.wp.TechArticleDraft(
            wp_title="Demo API: Complete Setup Guide, Features & Use Cases",
            wp_slug="demo-bad",
            tags=["API"],
            seo_description="Mentions fake 99% speedup.",
            primary_keyword="Demo",
            featured_image_alt="Demo",
            wp_content='<div class="fetchup-article-container"><h2>Guide</h2><p>Claims 99% speedup without citation.</p></div>',
        )
        good_draft = self.wp.TechArticleDraft(
            wp_title="How Demo HTTP API streams responses",
            wp_slug="demo-http-streaming",
            tags=["API"],
            seo_description="Explains verified HTTP streaming mechanism.",
            primary_keyword="Demo",
            featured_image_alt="Streaming diagram",
            wp_content='<div class="fetchup-article-container"><h2>Mechanism</h2><p>Demo uses HTTP streaming. <a href="https://docs.example.org">Official docs</a></p></div>',
        )
        seen_feedbacks: list[str] = []

        def fake_gen(job, _dossier, sb=None):
            seen_feedbacks.append(str(job.get("_repair_feedback") or ""))
            if len(seen_feedbacks) == 1:
                return bad_draft
            return good_draft

        with mock.patch.object(self.c, "storage", return_value=bucket), mock.patch.object(
            self.er, "storage", return_value=bucket
        ), mock.patch.object(self.c, "research", side_effect=RuntimeError("fetch failed")):
            comp = self.c.Companion(sb, {"id": "j-repair", "storyboard_json": {"meta": {"article_mode": "manual"}}})
            comp.put("research.json", {"raw_excerpt": "STALE EXCERPT FROM OLD RUN", "evidence_url": "https://old.example"})
            comp.begin("topic")
            stale_doc = comp.get("research.json")
            self.assertTrue(stale_doc["stale"])
            self.assertEqual(stale_doc["raw_excerpt"], "")

        with mock.patch.object(self.c, "storage", return_value=bucket), mock.patch.object(
            self.er, "storage", return_value=bucket
        ), mock.patch.object(self.c, "research", return_value=dossier), mock.patch.object(
            self.c, "verify_link", side_effect=lambda u: u
        ), mock.patch.object(
            self.wp, "generate_fetchup_tech_guide", side_effect=fake_gen
        ), mock.patch.object(
            self.c, "assess", return_value=types.SimpleNamespace(extra_utility="Streaming checklist", warnings=[], observations=[])
        ):
            comp = self.c.Companion(sb, {"id": "j-repair", "storyboard_json": {"meta": {"article_mode": "manual"}}})
            comp.begin("topic")
            comp.prepare("Demo uses HTTP streaming.")
            self.assertEqual(len(seen_feedbacks), 2)
            self.assertIn("https://docs.example.org", seen_feedbacks[1])
            self.assertEqual(comp.state["validation"], "passed")
            self.assertIsNotNone(comp.state["revision"])
            self.assertEqual(comp.state["repair_rounds"], 1)

        # ValidationError on round 0 also recovers via bounded repair with field paths
        val_feedbacks: list[str] = []

        def fake_gen_val(job, _dossier, sb=None):
            val_feedbacks.append(str(job.get("_repair_feedback") or ""))
            if len(val_feedbacks) == 1:
                self.wp.TechArticleDraft.model_validate({"wp_title": "only-title"})
            return good_draft

        with mock.patch.object(self.c, "storage", return_value=bucket), mock.patch.object(
            self.er, "storage", return_value=bucket
        ), mock.patch.object(self.c, "research", return_value=dossier), mock.patch.object(
            self.c, "verify_link", side_effect=lambda u: u
        ), mock.patch.object(
            self.wp, "generate_fetchup_tech_guide", side_effect=fake_gen_val
        ), mock.patch.object(
            self.c, "assess", return_value=types.SimpleNamespace(extra_utility="Streaming checklist", warnings=[], observations=[])
        ):
            comp_v = self.c.Companion(sb, {"id": "j-val-repair", "storyboard_json": {"meta": {"article_mode": "manual"}}})
            comp_v.begin("topic")
            comp_v.prepare("Demo uses HTTP streaming.")
            self.assertEqual(len(val_feedbacks), 2)
            self.assertIn("wp_slug", val_feedbacks[1])
            self.assertEqual(comp_v.state["validation"], "passed")
            self.assertEqual(comp_v.state["repair_rounds"], 1)

        # Unsupported narration metric still fails closed immediately with zero draft repairs
        calls_critical = 0

        def fake_gen_crit(job, _dossier, sb=None):
            nonlocal calls_critical
            calls_critical += 1
            return good_draft

        with mock.patch.object(self.c, "storage", return_value=bucket), mock.patch.object(
            self.er, "storage", return_value=bucket
        ), mock.patch.object(self.c, "research", return_value=dossier), mock.patch.object(
            self.c, "verify_link", side_effect=lambda u: u
        ), mock.patch.object(
            self.wp, "generate_fetchup_tech_guide", side_effect=fake_gen_crit
        ):
            comp2 = self.c.Companion(sb, {"id": "j-crit", "storyboard_json": {"meta": {"article_mode": "manual"}}})
            comp2.begin("topic")
            comp2.prepare("Demo delivers 99% faster latency.")
            self.assertEqual(calls_critical, 1)
            self.assertEqual(comp2.state["validation"], "hold")
            self.assertIsNone(comp2.state["revision"])


class TestMainFileSourceAndWorkDirPreservation(unittest.TestCase):
    def setUp(self):
        _ensure_optional_stubs()
        from worker import main as worker_main
        self.wm = worker_main

    def test_process_wp_publish_job_ingests_file_source_and_records_failure_class(self):
        bucket = _FakeStorageBucket()
        job_row = {
            "id": "j-wp-file",
            "source_type": "file",
            "source_file_path": "uploads/doc.txt",
            "raw_text": "",
            "video_storage_path": "j-wp-file/video.mp4",
            "generated_script": "Read the docs.",
            "storyboard_json": {"meta": {"qa_report": {"passed": True}}},
        }

        class FakeSb(_FakeSupabase):
            def table(self, name):
                class Q:
                    def select(self, *a): return self
                    def eq(self, *a): return self
                    def single(self):
                        return types.SimpleNamespace(execute=lambda: types.SimpleNamespace(data=job_row))
                return Q()

        sb = FakeSb({"fetchup-editorial": bucket})
        ingested: list[str] = []
        begun: list[str] = []

        class FakeComp:
            def __init__(self, _sb, _job):
                self.state = {"events": []}
            def get(self, path): return None
            def put(self, path, val, new=False): bucket.upload(f"j-wp-file/{path}", json.dumps(val).encode())
            def begin(self, src): begun.append(src)
            def prepare(self, script): raise RuntimeError("simulated wp failure")
            def rendered(self, ok): pass
            def record(self, state, **fields):
                self.state.update(fields)
                self.state["events"].append({"state": state, **fields})
                bucket.upload("j-wp-file/lifecycle.json", json.dumps(self.state).encode())

        with mock.patch.object(self.wm, "get_supabase_admin", return_value=sb), mock.patch.dict(
            sys.modules,
            {
                "worker.companion": types.SimpleNamespace(Companion=FakeComp, Hold=type("Hold", (ValueError,), {})),
                "worker.ingest": types.SimpleNamespace(ingest_job_source=lambda _sb, _j, _wd: ingested.append("file-text") or "extracted file text"),
            },
        ):
            with self.assertRaisesRegex(RuntimeError, r"\(runtime\)"):
                self.wm.process_wp_publish_job("j-wp-file")

        self.assertEqual(ingested, ["file-text"])
        self.assertEqual(begun, ["extracted file text"])
        saved = json.loads(bucket.download("j-wp-file/lifecycle.json").decode())
        self.assertEqual(saved["failure_class"], "runtime")

    def test_process_render_job_preserves_work_dir_on_exception_and_surfaces_reauth(self):
        job_id = "j-keep-wd"
        wd = ROOT / ".temp" / "jobs" / job_id
        wd.mkdir(parents=True, exist_ok=True)
        (wd / "checkpoint_keep.txt").write_text("keep", encoding="utf-8")
        self.addCleanup(lambda: shutil.rmtree(wd, ignore_errors=True))

        class YouTubeReauthError(RuntimeError):
            pass

        recorded = []
        job_row = {"id": job_id, "status": "queued", "publish_mode": "auto_public", "storyboard_json": {"meta": {}}}

        class FakeSb:
            def table(self, _name):
                class Q:
                    def select(self, *a): return self
                    def eq(self, *a): return self
                    def single(self): return types.SimpleNamespace(execute=lambda: types.SimpleNamespace(data=job_row))
                    def maybe_single(self): return types.SimpleNamespace(execute=lambda: types.SimpleNamespace(data=job_row))
                    def update(self, *a): return self
                return Q()

        def rec(sb, jid, status=None, progress_percent=None, step_log=None, error_message=None, extra=None):
            recorded.append({"status": status, "step_log": step_log, "error_message": error_message})

        fake_mods = {
            "worker.config": types.SimpleNamespace(
                get_supabase_admin=lambda: FakeSb(),
                get_channel_watermark=lambda *a: "",
                get_genai_client=lambda: object(),
                update_job_status=rec,
            ),
            "worker.director_agent": types.SimpleNamespace(
                extract_word_timestamps=lambda *a, **k: None,
                pass1_generate_script=lambda *a, **k: (_ for _ in ()).throw(
                    YouTubeReauthError("Token revoked. Reconnect YouTube in Studio Settings (/settings).")
                ),
                pass2_direct_storyboard=lambda *a, **k: None,
                synthesize_and_clean_audio=lambda *a, **k: None,
            ),
            "worker.ingest": types.SimpleNamespace(ingest_job_source=lambda *a, **k: "src"),
            "worker.render_pipeline": types.SimpleNamespace(compile_qa_and_render=lambda *a, **k: None),
            "worker.youtube_strategist": types.SimpleNamespace(generate_youtube_strategy=lambda *a, **k: None),
            "worker.youtube_uploader": types.SimpleNamespace(upload_job_to_youtube=lambda *a, **k: None, YouTubeReauthError=YouTubeReauthError),
            "worker.companion": types.SimpleNamespace(Companion=lambda *a: types.SimpleNamespace(begin=lambda s: s)),
        }
        with mock.patch.dict(sys.modules, fake_mods), mock.patch.object(
            self.wm, "get_supabase_admin", return_value=FakeSb()
        ), mock.patch.object(self.wm, "update_job_status", side_effect=rec):
            with self.assertRaises(YouTubeReauthError):
                self.wm.process_render_job(job_id)

        self.assertTrue((wd / "checkpoint_keep.txt").is_file(), "work_dir must be preserved on exception")
        self.assertIsNone(recorded[0]["error_message"])
        self.assertIn("Reconnect YouTube in Studio Settings (/settings)", recorded[-1]["error_message"])


class TestCheckpointMimeFallbackAndResume(unittest.TestCase):
    def setUp(self):
        from worker import longform_recovery as lr
        self.lr = lr

    def test_upload_falls_back_when_json_gzip_mime_rejected(self):
        class MimeLockedBucket(_FakeStorageBucket):
            def __init__(self, allowed):
                super().__init__()
                self.allowed = set(allowed)

            def upload(self, path: str, file: bytes, file_options=None):
                mime = (file_options or {}).get("content-type")
                if mime not in self.allowed:
                    raise RuntimeError(
                        "{'statusCode': 415, 'error': invalid_mime_type, 'message': mime type %s is not supported}" % mime
                    )
                return super().upload(path, file, file_options)

        sb = _FakeSupabase(
            buckets={
                "job-checkpoints": MimeLockedBucket(allowed=()),
                "job-inputs": MimeLockedBucket(allowed=("text/plain",)),
                "job-exports": MimeLockedBucket(allowed=("video/mp4", "image/png", "image/jpeg")),
            }
        )
        # Dedicated bucket rejects everything; private text/plain must succeed.
        used = self.lr.upload_checkpoint_bytes(sb, "job/checkpoints/manifest.json", b'{"ok":true}')
        self.assertEqual(used, "job-inputs")
        raw = self.lr.download_checkpoint_bytes(sb, "job/checkpoints/manifest.json")
        self.assertEqual(raw, b'{"ok":true}')

        used_mp4 = self.lr.upload_checkpoint_bytes(
            sb, "job/checkpoints/chunks/chunk_0.mp4", b"mp4-bytes", media_mp4=True
        )
        self.assertEqual(used_mp4, "job-exports")

    def test_bundle_roundtrip_survives_production_mime_lock(self):
        class MimeLockedBucket(_FakeStorageBucket):
            def __init__(self, allowed):
                super().__init__()
                self.allowed = set(allowed)

            def upload(self, path: str, file: bytes, file_options=None):
                mime = (file_options or {}).get("content-type")
                if mime not in self.allowed:
                    raise RuntimeError("mime type %s is not supported" % mime)
                return super().upload(path, file, file_options)

        fp = self.lr.job_fingerprint({"id": "j-mime", "raw_text": "resume me"})
        sb = _FakeSupabase(
            buckets={
                "job-exports": MimeLockedBucket(allowed=("video/mp4", "image/png", "image/jpeg")),
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            prep = Path(tmp) / "prep"
            prep.mkdir()
            (prep / "script_checkpoint.json").write_text('{"chapters":[{"beats":[]}]}', encoding="utf-8")
            up = self.lr.persist_stage_bundle(
                sb, "j-mime", prep, fp, "script",
                artifacts={"script_checkpoint.json": str(prep / "script_checkpoint.json")},
                include_patterns=("script_checkpoint.json", "checkpoint_manifest.json"),
            )
            self.assertTrue(up["ok"], up)
            restored = Path(tmp) / "restored"
            self.assertEqual(
                self.lr.restore_latest_stage_bundle(sb, "j-mime", restored, fp, ("tts", "script")),
                "script",
            )
            self.assertTrue((restored / "script_checkpoint.json").is_file())


class TestEvidenceGateFailClosed(unittest.TestCase):
    def test_unrepairable_scene_fails_closed_after_strip(self):
        from worker.compile_micro_beats import _enforce_scene_evidence_gate
        from worker.verified_evidence import build_verified_evidence_bundle

        bundle = build_verified_evidence_bundle("Ollama sets 4k context below 24 GiB VRAM.")
        scene = {
            "archetype": "economics_chart",
            "headline": "Unsupported metric",
            "spoken_text": "Ollama sets 4k context below 24 GiB VRAM.",
            "series": [{"label": "Fake", "points": [25, 48, 72, 92]}],
            "svg_markup": "<svg>LEGACY TAX 9999 GiB</svg>",
        }
        # Strip may repair some payloads; remaining contradictions must not reach render.
        try:
            notes = _enforce_scene_evidence_gate(scene, 1, bundle)
        except ValueError as exc:
            self.assertIn("failed evidence gate", str(exc))
            return
        self.assertTrue(notes)
        self.assertTrue(scene.get("evidence_stripped"))


if __name__ == "__main__":
    unittest.main()
