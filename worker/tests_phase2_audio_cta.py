"""
Phase 2 verification suite:
1. 3-tier TTS cascade produces a valid MP3, respects TAIL_PAD_SEC >= 0.55, preserves n8n -> en-eight-en & intact API,
   and falls back cleanly when Kokoro weights are not cached locally.
2. Curated BGM + typed sfx_events (tick, whoosh, marker, shatter, page_flip) mix into stereo master where BGM RMS
   during a silent speech pause is > -45 dBFS (audible, zero silent-BGM regressions).
3. All 4 Phase 1 primitives + upgraded artifact_3d_cta emit valid timestamped sfx_events.
4. Playwright 1080x1920 DOM check on upgraded artifact_3d_cta confirms zero overflow & clean 3D cover + CTA pill.
"""
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.compile_hyperframes import compile_composition
from engine.swiss_components import (
    Swiss3DCtaSpec,
    SwissCascadeItem,
    SwissPriceZoomSpec,
    SwissScenePlan,
    compile_swiss_scene,
    sanitize_swiss_plan,
)
from worker.audio_mix import TAIL_PAD_SEC, mix_studio_audio
from worker.director_agent import normalize_text_for_tts, synthesize_and_clean_audio
from worker.sfx_synth import ensure_bgm_loops, ensure_sfx_pack


def _make_beat(text: str, start: float, end: float):
    tokens = text.split()
    step = (end - start) / max(1, len(tokens))
    words = [
        {"word": tok, "start": round(start + i * step, 2), "end": round(start + (i + 1) * step, 2)}
        for i, tok in enumerate(tokens)
    ]
    return {
        "text": text,
        "start": start,
        "end": end,
        "word_timings": words,
        "words": [{"w": w["word"], "t": w["start"]} for w in words],
        "expected_keywords": [w.strip(".,!?") for w in tokens if len(w.strip(".,!?")) >= 4][:4],
    }


def _measure_pcm_rms_dbfs(wav_path: Path, start_sec: float, dur_sec: float) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        n_ch = wf.getnchannels()
        wf.setpos(int(start_sec * sr))
        raw = wf.readframes(int(dur_sec * sr))
    samples = struct.unpack(f"<{len(raw) // 2}h", raw)
    if not samples:
        return -120.0
    sq = sum((s / 32768.0) ** 2 for s in samples) / len(samples)
    rms = math.sqrt(max(sq, 1e-12))
    return 20.0 * math.log10(rms)


class TestPhase2AudioAndCTA(unittest.TestCase):
    def test_tts_cascade_and_pronunciation(self):
        self.assertGreaterEqual(TAIL_PAD_SEC, 0.55)
        spoken = normalize_text_for_tts("Self-host n8n and connect your API today.")
        self.assertIn("en-eight-en", spoken)
        self.assertIn("API", spoken)

        old_auto = os.environ.get("KOKORO_AUTO_DOWNLOAD")
        old_el = os.environ.get("ELEVENLABS_API_KEY")
        os.environ["KOKORO_AUTO_DOWNLOAD"] = "false"
        os.environ.pop("ELEVENLABS_API_KEY", None)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_mp3 = synthesize_and_clean_audio("Self-host n8n and connect your API today.", Path(tmp))
                self.assertTrue(out_mp3.exists())
                self.assertGreater(out_mp3.stat().st_size, 5_000)
        finally:
            if old_auto is None:
                os.environ.pop("KOKORO_AUTO_DOWNLOAD", None)
            else:
                os.environ["KOKORO_AUTO_DOWNLOAD"] = old_auto
            if old_el is not None:
                os.environ["ELEVENLABS_API_KEY"] = old_el

    def test_bgm_audible_during_pause_and_all_five_sfx_mix(self):
        bgm_list = ensure_bgm_loops(ROOT_DIR / "assets" / "bgm")
        sfx_map = ensure_sfx_pack(ROOT_DIR / "assets" / "sfx")
        self.assertGreaterEqual(len(bgm_list), 3)
        for key in ("tick", "whoosh", "marker", "shatter", "page_flip"):
            self.assertIn(key, sfx_map)
            self.assertTrue(sfx_map[key].exists())

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            # 1s tone + 3s silence + 1s tone so we can measure BGM RMS in the 1.5s..3.5s silence window
            synth_voice = tmp_dir / "voice_with_pause.mp3"
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-f", "lavfi", "-i", "sine=frequency=220:duration=1.0:sample_rate=48000",
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=3.0",
                    "-f", "lavfi", "-i", "sine=frequency=220:duration=1.0:sample_rate=48000",
                    "-filter_complex", "[0:a]aformat=sample_fmts=fltp:channel_layouts=stereo,volume=-6dB[a0];[2:a]aformat=sample_fmts=fltp:channel_layouts=stereo,volume=-6dB[a2];[a0][1:a][a2]concat=n=3:v=0:a=1[out]",
                    "-map", "[out]", "-ar", "48000", "-ac", "2",
                    str(synth_voice),
                ],
                check=True,
                capture_output=True,
            )

            events = [
                {"t": 0.4, "type": "tick"},
                {"t": 0.9, "type": "whoosh"},
                {"t": 1.2, "type": "marker"},
                {"t": 3.8, "type": "shatter"},
                {"t": 4.2, "type": "page_flip"},
            ]
            master_mp3 = mix_studio_audio(
                voiceover_mp3=synth_voice,
                cut_times=[1.0, 4.0],
                pop_times=[],
                work_dir=tmp_dir,
                theme_id="swiss_studio",
                render_style="swiss_studio",
                sfx_events=events,
            )
            self.assertTrue(master_mp3.exists())

            master_wav = tmp_dir / "master_probe.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(master_mp3), "-ar", "48000", "-ac", "2", str(master_wav)],
                check=True,
                capture_output=True,
            )
            pause_rms_db = _measure_pcm_rms_dbfs(master_wav, start_sec=1.6, dur_sec=1.8)
            self.assertGreater(pause_rms_db, -45.0, f"BGM too quiet during voice pause: {pause_rms_db:.2f} dBFS")

    def test_primitives_and_3d_cta_emit_sfx_events_and_playwright_dom(self):
        from playwright.sync_api import sync_playwright

        logos = {
            "brand": "./assets/logos/n8n.svg",
            "competitor": "./assets/logos/notion.svg",
        }
        plans_beats = [
            (
                "scene1",
                1,
                SwissScenePlan(
                    component_type="persistent_hub_chapter",
                    surface_mode="primary",
                    headline="AppFlowy",
                    item_number="01",
                    brand_name="n8n",
                    competitor_name="Notion",
                ),
                _make_beat("Number one is AppFlowy, a free replacement for Notion.", 0.0, 3.0),
                {"whoosh", "tick"},
            ),
            (
                "scene2",
                2,
                SwissScenePlan(
                    component_type="live_media_plus_cascade",
                    surface_mode="elevated_white",
                    headline="Local Stack",
                    brand_name="n8n",
                    cascade_mode="cross",
                    cascade_items=[
                        SwissCascadeItem(label="No subscription", icon_slug="x_circle", mode="cross"),
                        SwissCascadeItem(label="No cloud lock", icon_slug="x_circle", mode="cross"),
                    ],
                ),
                _make_beat("No subscription and no cloud lock.", 3.0, 6.0),
                {"tick"},
            ),
            (
                "scene3",
                3,
                SwissScenePlan(
                    component_type="kinetic_type_breather",
                    surface_mode="primary",
                    headline="Zero Limits",
                    breather_emphasis=["device"],
                ),
                _make_beat("Your data stays on your device.", 6.0, 8.8),
                {"marker"},
            ),
            (
                "scene4",
                4,
                SwissScenePlan(
                    component_type="price_zoom_highlighter",
                    surface_mode="elevated_white",
                    headline="Notion Plus",
                    brand_name="Notion",
                    price_callout=SwissPriceZoomSpec(brand_name="Notion Plus", price="$12/mo"),
                ),
                _make_beat("Stop paying $12 per month forever.", 8.8, 11.8),
                {"marker"},
            ),
            (
                "scene5",
                5,
                SwissScenePlan(
                    component_type="artifact_3d_cta",
                    surface_mode="primary",
                    headline="Free Setup",
                    cta_3d=Swiss3DCtaSpec(
                        book_title="FREE GITHUB STACK",
                        book_subtitle="2026 SETUP GUIDE",
                        inside_heading="Inside This List",
                        inside_points=["Docker Compose YAML", "Local Ollama Config", "Zero SaaS Fees"],
                        cta_pill='Comment "STACK" + Subscribe',
                        icon="book",
                    ),
                ),
                _make_beat("Comment STACK and subscribe for the complete free setup list.", 11.8, 15.2),
                {"page_flip", "tick"},
            ),
        ]

        compiled_scenes = []
        all_words = []
        for sid, idx, plan, beat, expected_types in plans_beats:
            cs = compile_swiss_scene(
                sid=sid,
                idx=idx,
                plan=sanitize_swiss_plan(plan, beat),
                beat=beat,
                resolved_logos=logos,
            )
            ev_types = {ev["type"] for ev in cs.get("sfx_events", [])}
            for et in expected_types:
                self.assertIn(et, ev_types, f"{sid} missing sfx_event '{et}': {cs.get('sfx_events')}")
            if plan.component_type == "artifact_3d_cta":
                self.assertNotIn("swiss-top-pill", cs["html_content"])
                self.assertNotIn("swiss-phrase-zone", cs["html_content"])
            all_words.extend(beat["word_timings"])
            compiled_scenes.append(
                {
                    "scene_id": sid,
                    "headline": plan.headline,
                    "eyebrow": plan.kicker or f"STEP {idx:02d}",
                    "visual_grammar": plan.component_type,
                    "start_sec": beat["start"],
                    "end_sec": beat["end"],
                    "cut_sec": beat["end"],
                    "transition_type": "whip_pan_left",
                    "surface_mode": plan.surface_mode,
                    "spoken_text": beat["text"],
                    "html_content": cs["html_content"],
                    "gsap_script": cs["gsap_script"],
                }
            )

        with tempfile.TemporaryDirectory() as tmp:
            hf_dir = Path(tmp) / "hf_project"
            hf_dir.mkdir(parents=True, exist_ok=True)
            sb_path = Path(tmp) / "storyboard.json"
            ts_path = Path(tmp) / "timestamps.json"
            html_path = hf_dir / "index.html"
            sb_path.write_text(
                json.dumps(
                    {
                        "title": "Phase 2 CTA Check",
                        "theme_id": "swiss_studio",
                        "render_style": "swiss_studio",
                        "skin_pack": "porcelain_cobalt",
                        "watermark": "",
                        "scenes": compiled_scenes,
                    }
                ),
                encoding="utf-8",
            )
            ts_path.write_text(json.dumps({"words": all_words, "duration": 15.8}), encoding="utf-8")
            compile_composition(
                storyboard_path=sb_path,
                timestamps_path=ts_path,
                audio_src="",
                out_html_path=html_path,
                watermark_override="",
            )

            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except Exception:
                    browser = p.chromium.launch(headless=True, channel="chrome")
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                page.goto(html_path.as_uri(), wait_until="load")
                page.wait_for_function('() => Boolean(window.__timelines && window.__timelines["main"])', timeout=15000)

                cta_check = page.evaluate(
                    """() => {
                        window.__timelines["main"].seek(14.0, false);
                        const s5 = document.querySelector('#scene5');
                        const cover = document.querySelector('#scene5-book-cover');
                        const pill = document.querySelector('#scene5-cta-pill');
                        const offenders = Array.from(s5.querySelectorAll('*'))
                            .filter(el => !String(el.className || '').includes('scene-backdrop'))
                            .map(el => ({
                                id: el.id,
                                right: Math.round(el.getBoundingClientRect().right),
                                left: Math.round(el.getBoundingClientRect().left),
                                bottom: Math.round(el.getBoundingClientRect().bottom),
                            }))
                            .filter(x => x.right > 1082 || x.left < -2 || x.bottom > 1922);
                        return {
                            coverOk: Boolean(cover),
                            pillText: pill ? pill.innerText.trim() : '',
                            pillOpacity: pill ? parseFloat(getComputedStyle(pill).opacity) : 0,
                            offenders,
                        };
                    }"""
                )
                self.assertTrue(cta_check["coverOk"])
                self.assertIn("STACK", cta_check["pillText"])
                self.assertGreater(cta_check["pillOpacity"], 0.8)
                self.assertEqual(cta_check["offenders"], [], f"CTA overflow: {cta_check['offenders']}")
                browser.close()

    def test_four_procedural_bgm_presets_stereo_and_no_clipping(self):
        import struct
        import wave
        from worker.sfx_synth import BGM_PRESET_FILES, ensure_bgm_loops

        with tempfile.TemporaryDirectory() as tmp:
            bgm_dir = Path(tmp) / "bgm"
            paths = ensure_bgm_loops(bgm_dir)
            self.assertEqual(len(paths), 4)
            names = {p.name for p in paths}
            self.assertEqual(names, set(BGM_PRESET_FILES.values()))

            for p in paths:
                self.assertTrue(p.exists())
                with wave.open(str(p), "rb") as wf:
                    self.assertEqual(wf.getnchannels(), 2)
                    self.assertEqual(wf.getsampwidth(), 2)
                    self.assertEqual(wf.getframerate(), 44100)
                    raw = wf.readframes(wf.getnframes())
                samples = struct.unpack(f"<{len(raw) // 2}h", raw)
                peak = max(abs(s) for s in samples) / 32767.0
                self.assertGreater(peak, 0.05, f"{p.name} unexpectedly silent")
                self.assertLessEqual(peak, 0.95, f"{p.name} clipped: peak={peak:.3f}")

    def test_audio_mix_vocal_eq_custom_bgm_and_outro_audible(self):
        import math
        import struct
        import subprocess
        import wave
        from unittest.mock import patch
        from worker.audio_mix import _find_bgm_track, mix_studio_audio
        from worker.qa_gate import _measure_outro_mean_db

        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            bgm_dir = tmp_p / "bgm"
            bgm_dir.mkdir(parents=True, exist_ok=True)
            custom_wav = bgm_dir / "custom_ambient.wav"
            with wave.open(str(custom_wav), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(44100)
                wf.writeframes(b"\x10\x00" * 44100)
            picked = _find_bgm_track("swiss_studio", bgm_preset="custom_ambient.wav", bgm_dir_override=bgm_dir)
            self.assertEqual(picked.name, "custom_ambient.wav")

            voice_wav = tmp_p / "voice.wav"
            out_mp3 = tmp_p / "mixed.mp3"
            sr = 16000
            with wave.open(str(voice_wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                frames = bytearray()
                for i in range(sr * 5):
                    val = int(4200 * math.sin(2.0 * math.pi * 210.0 * i / sr)) if i < sr * 4 else 0
                    frames.extend(struct.pack("<h", val))
                wf.writeframes(bytes(frames))

            captured_cmds = []
            orig_run = subprocess.run

            def spy_run(cmd, *args, **kwargs):
                if isinstance(cmd, list) and cmd and cmd[0] == "ffmpeg" and "-filter_complex" in cmd:
                    captured_cmds.append(" ".join(str(x) for x in cmd))
                return orig_run(cmd, *args, **kwargs)

            with patch("worker.audio_mix.subprocess.run", side_effect=spy_run):
                res_path = mix_studio_audio(
                    voiceover_mp3=voice_wav,
                    cut_times=[2.0],
                    pop_times=[],
                    work_dir=tmp_p,
                    theme_id="swiss_studio",
                    out_path=out_mp3,
                    render_style="swiss_studio",
                    target_duration_sec=5.6,
                    bgm_preset="minimal_marimba",
                    job_id="job-bgm-test",
                )
            self.assertTrue(res_path.exists())
            self.assertTrue(any("equalizer=f=2200:t=q:w=1.2:g=-4.5" in c for c in captured_cmds))
            self.assertTrue(any("sidechaincompress=threshold=0.025:ratio=4:attack=120:release=450" in c for c in captured_cmds))
            outro_db = _measure_outro_mean_db(res_path, 5.6)
            self.assertGreater(outro_db, -55.0, f"Outro BGM quiet ({outro_db} dB)")

    def test_gemini_38_tts_v1beta_beats_pcm_and_fallback_cascade(self):
        import math
        import struct
        import wave
        from unittest.mock import MagicMock, patch
        from worker.director_agent import (
            NarrationBeat,
            _synthesize_gemini_tts,
            get_last_tts_engine,
            strip_speech_tags,
            synthesize_and_clean_audio,
        )

        # 1. strip_speech_tags removes <short pause> cleanly
        self.assertEqual(
            strip_speech_tags("Look at the bill. <short pause> It's zero dollars."),
            "Look at the bill. It's zero dollars.",
        )

        # 2. _synthesize_gemini_tts uses api_version="v1beta", passes beat speech_metadata, and wraps raw 24kHz PCM
        sr = 24000
        pcm_16s = b"".join(
            struct.pack("<h", int(8000 * math.sin(2.0 * math.pi * 220.0 * i / sr)))
            for i in range(sr * 16)
        )
        fake_part = MagicMock()
        fake_part.inline_data.data = pcm_16s
        fake_resp = MagicMock()
        fake_resp.candidates = [MagicMock(content=MagicMock(parts=[fake_part]))]

        captured_client_kwargs = {}
        captured_gen_kwargs = {}
        fake_client = MagicMock()

        def fake_gen(**kwargs):
            captured_gen_kwargs.update(kwargs)
            return fake_resp

        fake_client.models.generate_content.side_effect = fake_gen

        def fake_client_ctor(**kwargs):
            captured_client_kwargs.update(kwargs)
            return fake_client

        beats = [
            NarrationBeat(beat="hook", style="intrigued, crisp pace", text="A solo dev <short pause> cut $4,800."),
            NarrationBeat(beat="cta", style="warm sign-off", text="Comment GUIDE for the full setup."),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out_wav = Path(tmp) / "g38.wav"
            with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), \
                 patch("google.genai.Client", side_effect=fake_client_ctor):
                ok = _synthesize_gemini_tts(
                    beats,
                    out_wav,
                    model_name="gemini-3.8-flash-tts",
                    voice_preset="charon_storyteller",
                    min_duration_sec=15.0,
                )
            self.assertTrue(ok)
            self.assertEqual(captured_client_kwargs.get("http_options"), {"api_version": "v1beta", "timeout": 45000})
            self.assertEqual(captured_gen_kwargs.get("model"), "gemini-3.8-flash-tts")
            with wave.open(str(out_wav), "rb") as wf:
                self.assertEqual(wf.getframerate(), 24000)
                self.assertEqual(wf.getnchannels(), 1)
                self.assertGreaterEqual(wf.getnframes() / wf.getframerate(), 15.0)

            # 3. Fallback cascade: gemini-3.8-flash-tts timeout -> gemini-3.8-flash-lite-tts -> kokoro
            tried_models = []

            def fake_gem_synth(src, wav_p, *, model_name, **kw):
                tried_models.append(model_name)
                return False

            with patch("worker.director_agent._synthesize_gemini_tts", side_effect=fake_gem_synth), \
                 patch("worker.director_agent._synthesize_elevenlabs", return_value=False), \
                 patch("worker.director_agent._synthesize_kokoro", side_effect=lambda txt, p: (p.write_bytes(b"RIFF" + b"\x00" * 40 + pcm_16s[:48000]), True)[1]):
                with wave.open(str(Path(tmp) / "k_dummy.wav"), "wb") as kwf:
                    kwf.setnchannels(1)
                    kwf.setsampwidth(2)
                    kwf.setframerate(24000)
                    kwf.writeframes(pcm_16s[:48000])
                clean_k = (Path(tmp) / "k_dummy.wav").read_bytes()
                with patch("worker.director_agent._synthesize_kokoro", side_effect=lambda txt, p: (p.write_bytes(clean_k), True)[1]):
                    out_mp3 = synthesize_and_clean_audio("Test narration.", Path(tmp) / "run")
            self.assertTrue(out_mp3.exists())
            self.assertEqual(tried_models, ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"])
            self.assertTrue(get_last_tts_engine().startswith("kokoro:"))

    def test_spoken_cadence_validator_and_narration_beats(self):
        from worker.director_agent import NarrationBeat, validate_spoken_cadence

        bad = "Furthermore, in conclusion, Enter AgentJam for your stack."
        hits = validate_spoken_cadence(bad)
        self.assertGreaterEqual(len(hits), 3)
        good = "Here's the catch. It didn't need a cloud cluster, and that's why it ran 40x faster."
        self.assertEqual(validate_spoken_cadence(good), [])
        b = NarrationBeat(beat="hook", style="intrigued", text="Look at the bill.")
        self.assertEqual(b.beat, "hook")

    def test_vocal_mastering_chain_dead_air_and_qa_loudness(self):
        import math
        import struct
        import wave
        from worker.director_agent import BROADCAST_VOCAL_CHAIN, _tighten_dead_air_wav

        self.assertIn("highpass=f=80", BROADCAST_VOCAL_CHAIN)
        self.assertIn("equalizer=f=180:t=q:w=1.0:g=2.2", BROADCAST_VOCAL_CHAIN)
        self.assertIn("equalizer=f=3200:t=q:w=1.2:g=2.5", BROADCAST_VOCAL_CHAIN)
        self.assertIn("acompressor=threshold=-18dB:ratio=2.8:attack=8:release=110:makeup=2", BROADCAST_VOCAL_CHAIN)
        self.assertIn("loudnorm=I=-14", BROADCAST_VOCAL_CHAIN)

        sr = 24000
        with tempfile.TemporaryDirectory() as tmp:
            in_w = Path(tmp) / "in.wav"
            out_w = Path(tmp) / "out.wav"
            # 0.5s speech + 1.2s dead air + 0.5s speech = 2.2s
            s_speech = [int(6000 * math.sin(2.0 * math.pi * 200.0 * i / sr)) for i in range(int(sr * 0.5))]
            s_sil = [0] * int(sr * 1.2)
            all_s = s_speech + s_sil + s_speech
            with wave.open(str(in_w), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(struct.pack(f"<{len(all_s)}h", *all_s))
            _tighten_dead_air_wav(in_w, out_w, max_gap_ms=480, target_gap_ms=240)
            with wave.open(str(out_w), "rb") as wf:
                out_dur = wf.getnframes() / float(wf.getframerate())
            self.assertLess(out_dur, 1.5, f"Expected 1.2s dead air tightened to ~0.24s, got total {out_dur:.2f}s")

    def test_compile_qa_and_render_job_row_scoping_no_unbound_local(self):
        from unittest.mock import MagicMock, patch
        import worker.render_pipeline as rp

        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp) / "job"
            work_dir.mkdir(parents=True, exist_ok=True)
            audio_p = work_dir / "voice.mp3"
            audio_p.write_bytes(b"ID3" + b"\x00" * 512)
            ts_p = work_dir / "timestamps.json"
            ts_p.write_text(json.dumps({"duration": 4.0, "words": []}), encoding="utf-8")

            fake_sb = MagicMock()
            fake_sb.table.return_value.select.return_value.eq.return_value.single.return_value.execute.return_value.data = {
                "id": "job-rqa-1",
                "publish_mode": "review_before_upload",
                "storyboard_json": {
                    "meta": {
                        "bgm_preset": "minimal_marimba",
                        "voice_preset": "fenrir_investigative",
                        "video_canvas": "light_studio",
                    }
                },
            }
            fake_sb.storage.from_.return_value.get_public_url.return_value = "https://example.com/v.mp4"

            sb_dict = {
                "title": "DuckDB",
                "theme_id": "swiss_studio",
                "render_style": "swiss_studio",
                "meta": {},
                "scenes": [{
                    "scene_id": "scene1",
                    "headline": "DuckDB",
                    "eyebrow": "STEP 01",
                    "visual_grammar": "kinetic_type_breather",
                    "start_sec": 0.0,
                    "end_sec": 4.0,
                    "cut_sec": 4.0,
                    "spoken_text": "DuckDB runs fast.",
                }],
            }

            def fake_pw_render(html_path, audio_path, out_mp4, fps=30):
                out_mp4.write_bytes(b"\x00" * 2048)

            def fake_cover(out_jpg, **kw):
                out_jpg.write_bytes(b"jpg")
                return {"ok": True, "cover_archetype": "editorial_card_cover", "cover_model": "playwright_html"}

            with patch.dict(os.environ, {
                "WP_AUTO_PUBLISH_GUIDE": "true",
                "WP_USERNAME": "u",
                "WP_APP_PASSWORD": "p",
            }), \
                 patch("worker.render_pipeline.generate_scene_images", return_value={"count": 0, "avg_sec_per_image": 0, "models_used": []}), \
                 patch("worker.render_pipeline.mix_studio_audio", return_value=audio_p) as m_mix, \
                 patch("worker.thumbnail_designer.generate_shorts_cover_with_meta", side_effect=fake_cover), \
                 patch("worker.render_pipeline.compile_composition", return_value={"ok": True}), \
                 patch("worker.render_pipeline.self_healing_qa_loop", return_value=(True, {"failures": []})), \
                 patch("worker.render_pipeline._render_frames_with_playwright", side_effect=fake_pw_render), \
                 patch("worker.qa_gate.run_pre_publish_qa", return_value={"score": 98, "lufs": -14.0, "duration_sec": 4.0}), \
                 patch("worker.render_pipeline.subprocess.run", return_value=MagicMock(returncode=1, stderr="mock")), \
                 patch("worker.wp_blog_publisher.publish_short_resource_to_fetchup", return_value={"wp_post_id": 1, "wp_post_url": "https://fetchup.xyz/a", "wp_post_status": "draft"}):
                out = rp.compile_qa_and_render(
                    sb=fake_sb,
                    genai_client=None,
                    job_id="job-rqa-1",
                    storyboard=sb_dict,
                    timestamps_path=ts_p,
                    audio_path=audio_p,
                    watermark="",
                    work_dir=work_dir,
                    job_row=None,
                )
            self.assertEqual(m_mix.call_args.kwargs["bgm_preset"], "minimal_marimba")
            self.assertEqual(out["qa_report"]["score"], 98)
            self.assertEqual(sb_dict["meta"]["voice_preset"], "fenrir_investigative")
            self.assertEqual(sb_dict["meta"]["bgm_preset"], "minimal_marimba")

    def test_first_run_strategy_job_preserves_voice_and_bgm_presets(self):
        from unittest.mock import MagicMock, patch
        import worker.main as wmain

        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp) / "job"
            work_dir.mkdir(parents=True, exist_ok=True)
            audio_p = work_dir / "voice.mp3"
            audio_p.write_bytes(b"ID3" + b"\x00" * 512)

            initial_job = {
                "id": "job-strategy-1",
                "status": "queued",
                "source_type": "text",
                "raw_text": "Topic: DuckDB",
                "instructions": "",
                "watermark_text": "",
                "publish_mode": "review_before_upload",
                "render_style": "swiss_studio",
                "storyboard_json": {
                    "meta": {
                        "voice_preset": "charon_storyteller",
                        "bgm_preset": "minimal_marimba",
                    }
                },
            }

            fake_sb = MagicMock()
            fake_sb.table.return_value.select.return_value.eq.return_value.single.return_value.execute.return_value.data = initial_job

            fake_script = MagicMock()
            fake_script.spoken_narration = "DuckDB runs analytics locally in milliseconds."
            fake_script.narration_beats = []

            fake_sb_obj = {
                "title": "DuckDB",
                "theme_id": "swiss_studio",
                "render_style": "swiss_studio",
                "meta": {},
                "scenes": [{
                    "scene_id": "scene1",
                    "headline": "DuckDB",
                    "eyebrow": "STEP 01",
                    "visual_grammar": "kinetic_type_breather",
                    "start_sec": 0.0,
                    "end_sec": 4.0,
                    "cut_sec": 4.0,
                    "spoken_text": "DuckDB runs analytics locally.",
                }],
            }

            def fake_compile_qa_and_render(**kwargs):
                import worker.render_pipeline as rp
                sb_dict = kwargs["storyboard"]
                job_row = kwargs["job_row"]
                job_meta = ((job_row.get("storyboard_json") or {}).get("meta") if isinstance(job_row, dict) else {}) or {}
                sb_meta = sb_dict.setdefault("meta", {})
                for mk in ("bgm_preset", "voice_preset", "video_canvas"):
                    if job_meta.get(mk) and not sb_meta.get(mk):
                        sb_meta[mk] = job_meta[mk]
                existing_meta = sb_dict.get("meta") if isinstance(sb_dict.get("meta"), dict) else {}
                sb_dict["meta"] = {**existing_meta, "tts_engine": "gemini-3.8-flash-tts", "qa_report": {"score": 99}}
                return {
                    "local_mp4": work_dir / "out.mp4",
                    "video_storage_path": "job-strategy-1/video.mp4",
                    "video_public_url": "https://example.com/v.mp4",
                    "thumbnail_public_url": "https://example.com/t.png",
                    "file_size_mb": 1.2,
                }

            with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key", "SUPABASE_URL": "https://x.supabase.co", "SUPABASE_SERVICE_ROLE_KEY": "k"}), \
                 patch.object(wmain, "get_supabase_admin", return_value=fake_sb), \
                 patch("worker.config.get_genai_client", return_value=MagicMock()), \
                 patch("worker.ingest.ingest_job_source", return_value="DuckDB source"), \
                 patch("worker.director_agent.pass1_generate_script", return_value=fake_script), \
                 patch("worker.director_agent.synthesize_and_clean_audio", return_value=audio_p) as m_tts, \
                 patch("worker.director_agent.extract_word_timestamps", return_value={"duration": 4.0, "words": []}), \
                 patch("worker.director_agent.pass2_direct_storyboard", return_value=fake_sb_obj), \
                 patch("worker.render_pipeline.compile_qa_and_render", side_effect=fake_compile_qa_and_render) as m_cqr, \
                 patch("worker.youtube_strategist.generate_youtube_strategy", return_value=MagicMock(yt_title="T", yt_description="D", yt_tags=[], yt_pinned_comment="C")), \
                 patch("worker.main.is_job_cancelled", return_value=False), \
                 patch.object(wmain, "ROOT_DIR", Path(tmp)):
                wmain.process_render_job("job-strategy-1")

            self.assertEqual(m_tts.call_args.kwargs["voice_preset"], "charon_storyteller")
            self.assertEqual(m_cqr.call_args.kwargs["job_row"]["storyboard_json"]["meta"]["bgm_preset"], "minimal_marimba")
            self.assertEqual(fake_sb_obj["meta"]["voice_preset"], "charon_storyteller")
            self.assertEqual(fake_sb_obj["meta"]["bgm_preset"], "minimal_marimba")


if __name__ == "__main__":
    unittest.main(verbosity=2)
