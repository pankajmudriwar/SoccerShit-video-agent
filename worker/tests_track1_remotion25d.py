"""Unit and static regression checks for Track 1 (2.5D Remotion motion & isometric SVGs)."""

from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TRACK1_FILES = (
    ROOT / "remotion" / "src" / "components" / "CameraRig25D.tsx",
    ROOT / "remotion" / "src" / "components" / "IsometricTechSvgs.tsx",
    ROOT / "remotion" / "src" / "InsiderForceLongform.tsx",
    ROOT / "remotion" / "src" / "fetchup.js",
)

BANNED_PLACEHOLDERS = (
    "Preview only",
    "Revisit the example",
    "Check the assumptions",
    "Share your findings",
    "Choose a small test",
    "Compare the result",
    "Tell us what changed",
)


class Track1Remotion25DTests(unittest.TestCase):
    def test_no_backdrop_mixblend_webgl_or_nondeterminism_in_track1_files(self) -> None:
        forbidden = (
            "backdropFilter",
            "backdrop-filter",
            "mixBlendMode",
            "mix-blend-mode",
            "WebGLRenderingContext",
            "three",
            "@react-three",
            "getContext(\"webgl",
            "getContext('webgl",
            "Math.random",
            "Date.now",
        )
        hits = []
        for path in TRACK1_FILES:
            text = path.read_text(encoding="utf-8")
            # Strip single-line and block comments before checking forbidden identifiers
            code_only = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
            code_only = re.sub(r"//.*", "", code_only)
            for token in forbidden:
                if token in ("three",):
                    if re.search(r"""from\s+["']three["']|require\(["']three["']\)""", code_only):
                        hits.append(f"{path.relative_to(ROOT)}: {token}")
                elif token in code_only:
                    hits.append(f"{path.relative_to(ROOT)}: {token}")
        self.assertEqual(hits, [], f"Forbidden GPU/compositing/nondeterministic tokens found: {hits}")

    def test_no_banned_placeholder_strings_in_track1_files(self) -> None:
        hits = []
        for path in TRACK1_FILES:
            text = path.read_text(encoding="utf-8").lower()
            for needle in BANNED_PLACEHOLDERS:
                if needle.lower() in text:
                    hits.append(f"{path.relative_to(ROOT)}: {needle}")
        self.assertEqual(hits, [], f"Banned placeholder strings found: {hits}")

    def test_camera_rig_25d_exports_and_contracts(self) -> None:
        src = (ROOT / "remotion" / "src" / "components" / "CameraRig25D.tsx").read_text(encoding="utf-8")
        for needle in (
            "export const CameraRig25D",
            "export const Plane25D",
            "perspective:",
            'transformStyle: "preserve-3d"',
            "translate3d(",
            "rotateX(",
            "rotateY(",
            "useCurrentFrame",
            "useVideoConfig",
            "spring(",
            "interpolate(",
            "preserveTopEdge",
        ):
            self.assertIn(needle, src, f"Missing {needle} in CameraRig25D.tsx")

    def test_isometric_tech_svgs_exports_and_deterministic_hooks(self) -> None:
        src = (ROOT / "remotion" / "src" / "components" / "IsometricTechSvgs.tsx").read_text(encoding="utf-8")
        for needle in (
            "export const IsometricMemoryStack",
            "export const DataPacketPipes",
            "export const LatencyTimelineSvg",
            "export const ArchitectureNodesSvg",
            "export const AnimatedTerminalWindow",
            "export const IsometricTechDiagram",
            "useCurrentFrame",
            "useVideoConfig",
            "spring(",
            "interpolate(",
            "useId",
        ):
            self.assertIn(needle, src, f"Missing {needle} in IsometricTechSvgs.tsx")

    def test_insider_force_longform_preserves_integrations_and_safe_zone(self) -> None:
        lf_src = (ROOT / "remotion" / "src" / "InsiderForceLongform.tsx").read_text(encoding="utf-8")
        for needle in (
            "import { Pro, library } from \"./scenes/Pro\";",
            "import { BlenderHybridScene } from \"./scenes/BlenderHybridScene\";",
            "import { Geometry, geometric, phase } from \"./scenes/Geometry\";",
            "import { CameraRig } from \"./components/CameraRig\";",
            "CameraRig25D",
            "Plane25D",
            "IsometricTechDiagram",
            "scene.blenderClip",
            "<BlenderHybridScene",
            "Object.hasOwn(library, scene.archetype)",
            "<Pro s={scene}",
            "<Geometry scene={scene}",
            "<CameraRig",
            "<KaraokeCaptions",
        ):
            self.assertIn(needle, lf_src, f"Missing {needle} in InsiderForceLongform.tsx")

        # Verify KaraokeCaptions stays inside the lower safe zone and Pro.tsx keeps animated empty CTA.
        captions_src = (ROOT / "remotion" / "src" / "components" / "KaraokeCaptions.tsx").read_text(encoding="utf-8")
        self.assertIn("bottom: 78", captions_src)
        self.assertIn("SAFE_INSET", captions_src)

        pro_src = (ROOT / "remotion" / "src" / "scenes" / "Pro.tsx").read_text(encoding="utf-8")
        self.assertNotIn("if(!steps.length) return null;", pro_src)
        self.assertIn("strokeDasharray", pro_src)

        # Check declared diagram panel bottoms stay strictly above caption top (1080 - 56 - 132 = 892).
        for top, height in re.findall(r"top:\s*(\d+),\s*width:\s*\d+,\s*height:\s*(\d+)", lf_src):
            self.assertLessEqual(
                int(top) + int(height),
                860,
                f"Diagram box bottom {int(top) + int(height)} encroaches on KaraokeCaptions safe zone",
            )

    def test_fetchup_preserves_pr23_and_single_export_contract(self) -> None:
        src = (ROOT / "remotion" / "src" / "fetchup.js").read_text(encoding="utf-8")
        self.assertNotIn("wide?908:1480", src)
        self.assertIn("rect(wide?0:91,wide?0:1480,wide?W:802,5,muted)", src)
        self.assertIn("group(0,-55,rect(-340,-200,680,400,a)", src)
        self.assertIn("+word(2,0,295,74)", src)
        self.assertIn("s.source||s.chapter||''", src)
        self.assertNotRegex(src, r"^\s*import\s", "fetchup.js must stay self-contained without imports")
        self.assertEqual(len(re.findall(r"\bexport\s+", src)), 1, "fetchup.js must have a single export")

    def test_fetchup_runtime_renders_all_families_and_openings(self) -> None:
        script = """
import { paint } from './remotion/src/fetchup.js';
import assert from 'node:assert/strict';

const samples = [
  { component: 'hud/radar', labels: ['NODE', 'FLOW', 'SYNC'], headline: 'Map Live Signals', seed: 1, camera: 'push', transition: 'cut', cue: 0.4, start: 1, duration: 4 },
  { component: 'product/orbit', labels: ['CORE', 'LENS', 'SPEC'], headline: 'Inspect Every Layer', seed: 2, camera: 'orbit', transition: 'slide', cue: 0.5, start: 2, duration: 4 },
  { component: 'type/poster', labels: ['READ', 'FIRST', 'LOGS'], headline: 'Keep Previous Logs', seed: 3, camera: 'drift', transition: 'zoom', cue: 0.45, start: 3, duration: 4 },
  { component: 'iso/stack', labels: ['VRAM', 'KV', 'GPU'], headline: 'Stack Memory Usage', seed: 4, camera: 'crane', transition: 'wipe', cue: 0.5, start: 4, duration: 4 },
  { component: 'data/bars', labels: ['A', 'B', 'C'], headline: 'Compare Latency Numbers', seed: 5, camera: 'snap', transition: 'iris', cue: 0.6, start: 5, duration: 4, source: 'Bench', metrics: [{ label: 'Old', display: '420ms', value: 420 }, { label: 'New', display: '48ms', value: 48 }] },
  { component: 'dev/terminal', labels: ['RUN', 'LOG', 'OK'], headline: 'Inspect Container Crash', seed: 6, camera: 'push', transition: 'shutter', cue: 0.5, start: 6, duration: 4, code: 'kubectl logs --previous', source: 'pod log excerpt' },
  { component: 'documentary/press', labels: ['DOC', 'FACT', 'NOTE'], headline: 'Verify Release Notes', seed: 7, camera: 'drift', transition: 'cut', cue: 0.4, start: 7, duration: 4 },
];

for (const wide of [false, true]) {
  const expectedBox = wide ? 'viewBox="0 0 1920 1080"' : 'viewBox="0 0 1080 1920"';
  for (const s of samples) {
    for (const t of [0, 0.5, 1]) {
      const svg = paint(s, t, wide);
      assert.ok(svg.startsWith('<svg '), `bad svg for ${s.component}`);
      assert.ok(svg.includes(expectedBox), `missing ${expectedBox} for ${s.component}`);
      assert.ok(!svg.includes('NaN'), `NaN in ${s.component} at t=${t}`);
      assert.ok(!svg.includes('undefined'), `undefined in ${s.component} at t=${t}`);
      assert.ok(!/preview only/i.test(svg), `placeholder text in ${s.component}`);
    }
  }
  for (const kind of ['split', 'break', 'before_after', 'reveal', 'compare', 'neutral']) {
    const opening = {
      open: true, start: 0, duration: 4, headline: 'Check backup before upgrade',
      openingScene: {
        kind, headline: 'Check backup before upgrade', spoken: 'Back up the database before upgrade.',
        source: 'database backup missing', beforeLabel: 'Paid', afterLabel: 'Local',
        cues: [{ at: 0, state: kind === 'break' ? 'working' : 'whole', phrase: 'Step one' }, { at: 2, state: kind === 'split' ? 'split' : 'replaced', phrase: 'Step two' }],
      },
    };
    const svg = paint(opening, 0.5, wide);
    assert.ok(svg.startsWith('<svg ') && svg.includes(expectedBox), `bad opening svg for ${kind}`);
    assert.ok(!svg.includes('NaN') && !svg.includes('undefined'), `bad value in opening ${kind}`);
  }
}
"""
        res = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)

    def test_check_scene_panels_handles_mixed_visual_and_non_visual_scenes(self) -> None:
        import importlib
        import json
        import sys
        import types
        from unittest.mock import patch

        from PIL import Image

        stub_added = False
        if "requests" not in sys.modules:
            try:
                importlib.import_module("requests")
            except ImportError:
                sys.modules["requests"] = types.ModuleType("requests")
                stub_added = True
        try:
            longform_qa = importlib.import_module("worker.longform_qa")
            visual_payload = {
                "kind": "architecture",
                "concept": "Context Memory Cost",
                "objective": "Show memory growth",
                "layout": "full",
                "basis": "illustration",
                "narration": "Context grows memory.",
                "component": "mechanism_flow",
                "quote": "",
                "rows": [
                    {"label": "VRAM", "detail": "GPU memory"},
                    {"label": "RAM", "detail": "Host memory"},
                ],
            }
            mixed_props = {
                "fps": 24,
                "scenes": [
                    {
                        "scene_index": 0,
                        "archetype": "editorial_headline_hook",
                        "startFrame": 0,
                        "durationInFrames": 72,
                        "transitionOutFrames": 8,
                        "micro_beats": [{"frame": 0}, {"frame": 36}],
                        "visual": visual_payload,
                    },
                    {
                        "scene_index": 1,
                        "archetype": "mechanism_flow",
                        "startFrame": 64,
                        "durationInFrames": 72,
                        # Intentionally omits visual, transitionOutFrames, micro_beats
                    },
                    {
                        "scene_index": 2,
                        "archetype": "clash_scorecard",
                        "startFrame": 136,
                        "durationInFrames": 48,
                        "transitionOutFrames": 0,
                        "micro_beats": [{"frame": 136}, {"frame": 160}],
                    },
                    {
                        "scene_index": 3,
                        "archetype": "isometric_stack",
                        "startFrame": 184,
                        "durationInFrames": 60,
                        "visual": visual_payload,
                        "items": ["VRAM", "KV", "Weights"],
                    },
                ],
            }
            captured_passages = []

            def fake_vision(_path, passages=None):
                captured_passages.extend(passages or [])
                return {"pass": True, "issues": []}

            dummy_img = Image.new("RGB", (480, 270), "#ffffff")
            with (
                patch.object(longform_qa, "_extract_frame_image", return_value=dummy_img),
                patch.object(longform_qa, "run_gemini_vision_qa", side_effect=fake_vision),
            ):
                res = longform_qa.check_scene_panels(Path("dummy.mp4"), mixed_props)
                self.assertTrue(res["pass"])
                self.assertEqual(res["issues"], [])
                self.assertEqual(res["planned_samples"], 5)
                sampled_ids = {json.loads(p)["id"] for p in captured_passages}
                self.assertEqual(sampled_ids, {0, 3})
                self.assertTrue(all("spoken" in json.loads(p) for p in captured_passages))
                self.assertTrue(all("quote" not in json.loads(p) for p in captured_passages))

                no_visual_props = {
                    "fps": 24,
                    "scenes": [mixed_props["scenes"][1], mixed_props["scenes"][2]],
                }
                empty_res = longform_qa.check_scene_panels(Path("dummy.mp4"), no_visual_props)
                self.assertEqual(empty_res, {"pass": True, "issues": [], "planned_samples": 0})
        finally:
            if stub_added:
                sys.modules.pop("requests", None)


if __name__ == "__main__":
    unittest.main()
