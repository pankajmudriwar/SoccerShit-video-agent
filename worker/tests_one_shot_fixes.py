"""Regression tests for the P0/P1 long-form & agent fixes."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from worker.longform_progression import validate_geometry
from worker.opening_hooks import clamp_headline, prepare_opening_shot

ROOT = Path(__file__).resolve().parent.parent


class OneShotFixRegressionTests(unittest.TestCase):
    def test_no_placeholder_or_generic_cta_strings_in_remotion_src(self) -> None:
        banned = (
            "Preview only",
            "Revisit the example",
            "Check the assumptions",
            "Share your findings",
            "Choose a small test",
            "Compare the result",
            "Tell us what changed",
        )
        src_dir = ROOT / "remotion" / "src"
        hits = []
        for path in sorted(src_dir.rglob("*")):
            if path.suffix not in {".ts", ".tsx", ".js", ".jsx"}:
                continue
            text = path.read_text(encoding="utf-8")
            for needle in banned:
                if needle.lower() in text.lower():
                    hits.append(f"{path.relative_to(ROOT)}: {needle}")
        self.assertEqual(hits, [], f"Hardcoded placeholder/CTA strings found: {hits}")
        pro_src = (ROOT / "remotion" / "src" / "scenes" / "Pro.tsx").read_text(encoding="utf-8")
        self.assertNotIn("if(!steps.length) return null;", pro_src)
        self.assertIn("strokeDasharray", pro_src)

    def test_validate_geometry_normalizes_multiline_table_whitespace(self) -> None:
        source = (
            "| VRAM | Context |\n"
            "| --- | --- |\n"
            "< 24 GiB VRAM: 4k context\n"
            "24-48 GiB VRAM: 32k context\n"
            ">= 48 GiB VRAM: 256k context\n"
        )
        scene = {
            "archetype": "waffle_grid",
            "headline": "VRAM context limits",
            "totalCount": 48,
            "before": 24,
            "after": 48,
            "geometry_evidence": "< 24 GiB VRAM: 4k context 24-48 GiB VRAM: 32k context >= 48 GiB VRAM: 256k context",
        }
        validate_geometry(scene, source)

        bad_scene = dict(scene, geometry_evidence="99 GiB VRAM: 4k context 24-48 GiB VRAM: 32k context")
        with self.assertRaises(ValueError):
            validate_geometry(bad_scene, source)

        short_scene = dict(scene, geometry_evidence="24 GiB")
        with self.assertRaises(ValueError):
            validate_geometry(short_scene, source)

    def test_headline_clamp_enforces_43_chars_even_when_code_equals_headline(self) -> None:
        long_text = "kubectl logs --previous pod-name --tail=200 --since=15m --container=api-gateway"
        self.assertGreater(len(long_text), 43)

        clamped = clamp_headline(long_text, 43)
        self.assertLessEqual(len(clamped), 43)
        self.assertLessEqual(len(clamped.encode("utf-16-le")), 86)

        shot = {
            "headline": long_text,
            "code": long_text,
            "spoken": f"{long_text}. This reveals the crash trace immediately.",
            "sourceText": long_text,
            "start": 0.0,
            "duration": 5.0,
        }
        prepare_opening_shot(shot, words=[], spoken=shot["spoken"], source=shot["sourceText"])
        self.assertLessEqual(len(shot["headline"]), 43)
        self.assertLessEqual(len(shot["headline"].encode("utf-16-le")), 86)
        self.assertGreater(len(shot["openingScene"]["headline"]), 43)

        # Ensure longform_pipeline.py no longer has the `code != headline` bypass
        pipeline_src = (ROOT / "worker" / "longform_pipeline.py").read_text(encoding="utf-8")
        self.assertNotIn('shot.get("code") != shot["headline"]', pipeline_src)

    def test_workflow_hygiene_and_audio_filter_order(self) -> None:
        for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
            text = wf.read_text(encoding="utf-8")
            if wf.name == "fetchup-articles.yml":
                self.assertEqual(re.findall(r"cron: [\'\"]([^\'\"]+)", text), ["30 2,13 * * *"])
            else:
                self.assertIsNone(re.search(r"^\s*schedule\s*:", text, re.M), f"schedule trigger found in {wf.name}")

        lf_wf = (ROOT / ".github" / "workflows" / "render-longform.yml").read_text(encoding="utf-8")
        self.assertNotIn("activate-stable-longform.sh", lf_wf)
        self.assertNotIn("c3487d0cf594329ade9f4b4071e45dc71cc109a3", lf_wf)
        self.assertIn("secrets.WP_PUBLISH_STATUS", lf_wf)

        for audio_file in ("worker/longform_audio.py", "worker/audio_mix.py"):
            src = (ROOT / audio_file).read_text(encoding="utf-8")
            ln_pos = src.find("loudnorm=I=-14.0:TP=-2.0:LRA=9")
            lim_pos = src.find("alimiter=limit=0.794:attack=5:release=50:level=0")
            self.assertGreater(ln_pos, -1, f"Missing TP=-2.0 loudnorm in {audio_file}")
            self.assertGreater(lim_pos, ln_pos, f"alimiter must follow loudnorm in {audio_file}")

        stitch_src = (ROOT / "remotion" / "scripts" / "stitch-chunks.mjs").read_text(encoding="utf-8")
        self.assertIn("apad,alimiter=limit=0.707:attack=5:release=50:level=0", stitch_src)

    def test_fetchup_wide_progress_bar_and_poster_clearance(self) -> None:
        fetchup_src = (ROOT / "remotion" / "src" / "fetchup.js").read_text(encoding="utf-8")
        self.assertNotIn("wide?908:1480", fetchup_src)
        self.assertIn("rect(wide?0:91,wide?0:1480,wide?W:802,5,muted)", fetchup_src)
        self.assertIn("group(0,-55,rect(-340,-200,680,400,a)", fetchup_src)
        self.assertIn("+word(2,0,295,74)", fetchup_src)

    def test_fetchup_type_strip_clears_split_clip_seam(self) -> None:
        fetchup_uri = (ROOT / "remotion" / "src" / "fetchup.js").as_uri()
        js = f"""
import {{ paint }} from {fetchup_uri!r};
const clipSeamX = 1920 * 0.47; // 902.4px from InsiderForceLongform.tsx inset(0 0 0 47%)
for (const camera of ['push', 'drift', 'orbit', 'crane', 'snap']) {{
  for (const t of [0, 0.05, 0.15, 0.35, 0.6, 1]) {{
    const svg = paint({{
      component: 'type/strip',
      labels: ['Proprietary', 'Compute', 'Trap'],
      headline: 'The Proprietary Compute Trap',
      camera,
      transition: 'cut',
      cue: 0.45,
      seed: 1,
      open: false,
    }}, t, true);
    const sceneMatch = svg.match(/<g transform="translate\\((1[-0-9.eE+]+) ([-0-9.eE+]+)\\) rotate\\(([-0-9.eE+]+)\\) scale\\(([-0-9.eE+]+)\\)" opacity="1">(.*?)<\\/g><rect x="0" y="0"/);
    if (!sceneMatch) throw new Error(`scene transform missing for ${{camera}} t=${{t}}`);
    const cx = Number(sceneMatch[1]);
    const sceneRot = Number(sceneMatch[3]);
    const sceneScale = Number(sceneMatch[4]);
    const strips = [...sceneMatch[5].matchAll(/<g transform="translate\\(([-0-9.eE+]+) ([-0-9.eE+]+)\\) rotate\\(([-0-9.eE+]+)\\) scale\\(1\\)" opacity="1"><rect x="([-0-9.eE+]+)" y="([-0-9.eE+]+)" width="([0-9.]+)" height="([0-9.]+)"[^>]*\\/><rect x="[-0-9.eE+]+" y="[-0-9.eE+]+" width="([0-9.]+)" height="([0-9.]+)"/g)];
    if (strips.length !== 3) throw new Error(`expected 3 strips, got ${{strips.length}} for ${{camera}} t=${{t}}`);
    for (const m of strips) {{
      const tx = Number(m[1]), rot = Number(m[3]), w = Number(m[6]), h = Number(m[7]);
      const rad = Math.abs((rot + sceneRot) * Math.PI / 180);
      const halfX = (w / 2) * Math.cos(rad) + (h / 2) * Math.sin(rad);
      const left = cx + (tx - halfX) * sceneScale;
      const right = cx + (tx + halfX) * sceneScale;
      if (left <= clipSeamX + 20) throw new Error(`strip clips left seam: left=${{left.toFixed(1)}} <= ${{clipSeamX + 20}} (${{camera}} t=${{t}})`);
      if (right >= 1900) throw new Error(`strip clips right edge: right=${{right.toFixed(1)}} >= 1900 (${{camera}} t=${{t}})`);
    }}
  }}
}}
console.log('STRIP_OK');
"""
        res = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"strip bounds check failed: {res.stderr or res.stdout}")
        self.assertIn("STRIP_OK", res.stdout)

    def test_headline_from_spoken_never_slices_mid_word(self) -> None:
        from worker.longform_semantic import _headline_from_spoken
        from worker.opening_hooks import clamp_headline

        spoken = "While VectorWare's mapping allows CPU best practices to improve GPU performance, programmers must still account"
        out = _headline_from_spoken(spoken)
        self.assertLessEqual(len(out), 60)
        self.assertNotIn("to impr", out)
        self.assertTrue(spoken.startswith(out), f"Unexpected headline: {out!r}")
        self.assertNotIn(out.split()[-1].lower(), {"to", "of", "the", "and", "with", "for"})

        hook_out = clamp_headline(spoken, 60)
        self.assertLessEqual(len(hook_out), 60)
        self.assertNotIn("to impr", hook_out)

    def test_motion_gate_skips_short_transition_only_scene(self) -> None:
        from PIL import Image, ImageDraw
        from worker.longform_motion import analyse

        def _make_frame(offset: int) -> Image.Image:
            im = Image.new("RGB", (640, 290), (15, 23, 42))
            draw = ImageDraw.Draw(im)
            draw.rectangle((40 + offset, 60, 240 + offset, 220), fill=(99, 210, 255))
            return im

        # Scene 1 spans frames 24..48; scene 0's transitionOutFrames=24 marks all scene 1 samples as transition.
        props = {
            "fps": 24,
            "durationInFrames": 48,
            "scenes": [
                {
                    "startFrame": 0,
                    "durationInFrames": 24,
                    "transitionOutFrames": 24,
                    "micro_beats": [{"frame": 0, "target_index": 0}],
                },
                {
                    "startFrame": 24,
                    "durationInFrames": 24,
                    "transitionOutFrames": 0,
                    "micro_beats": [{"frame": 24, "target_index": 0}],
                },
            ],
        }
        frames = [_make_frame(i * 35) for i in range(9)]  # t = 0.0 .. 2.0s (48f)
        res = analyse(frames, props=props, step=0.25)
        self.assertFalse(
            any("scene 1 target 0" in i for i in res["issues"]),
            f"Unexpected false positive on transition-only scene 1: {res['issues']}",
        )

    def test_aac_mux_true_peak_stays_below_minus_1_dbfs(self) -> None:
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("ffmpeg/ffprobe not installed in this environment")
        stitch_src = (ROOT / "remotion" / "scripts" / "stitch-chunks.mjs").read_text(encoding="utf-8")
        af_match = re.search(r'"-af",\s*"([^"]+)"', stitch_src)
        self.assertIsNotNone(af_match, "Could not locate -af filter string in stitch-chunks.mjs")
        stitch_af = af_match.group(1)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            loud_wav = tmp_dir / "loud.wav"
            muxed_mp4 = tmp_dir / "muxed.mp4"
            # Hot 0 dBFS multi-tone waveform (without loudnorm attenuation) to genuinely stress stitch_af against AAC overshoot.
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi",
                    "-i", "aevalsrc=0.95*sin(2*PI*997*t)+0.95*sin(2*PI*3313*t)+0.85*sin(2*PI*7507*t):d=2.0:s=48000",
                    "-af", "alimiter=limit=0.99:attack=1:release=20:level=0",
                    "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(loud_wav),
                ],
                check=True, capture_output=True, text=True,
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi",
                    "-i", "color=c=black:s=320x180:r=24:d=2.0",
                    "-i", str(loud_wav),
                    "-af", stitch_af,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-t", "2.0",
                    str(muxed_mp4),
                ],
                check=True, capture_output=True, text=True,
            )
            probe = subprocess.run(
                ["ffmpeg", "-hide_banner", "-nostats", "-i", str(muxed_mp4),
                 "-map", "0:a:0", "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                check=True, capture_output=True, text=True,
            )
            peaks = re.findall(r"Peak:\s+(-?[0-9.]+) dBFS", probe.stderr)
            self.assertTrue(peaks, f"No EBU R128 peak found: {probe.stderr[-300:]}")
            self.assertLessEqual(float(peaks[-1]), -1.0, f"AAC true-peak {peaks[-1]} dBFS > -1.0 dBFS")


if __name__ == "__main__":
    unittest.main()
