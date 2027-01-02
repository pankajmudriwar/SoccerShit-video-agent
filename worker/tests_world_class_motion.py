"""Motion-first planning and paint contracts for Shorts and long-form."""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestWorldClassMotion(unittest.TestCase):
    def test_plan_prefers_diagrams_over_kinetic_type(self) -> None:
        from worker.fetchup_motion import plan

        scenes = [
            {
                "headline": "Cloud agent API flow",
                "spoken_text": "The agent sends a request through the API gateway into the queue.",
                "start_sec": 0.0,
                "cut_sec": 4.0,
            },
            {
                "headline": "Cluster routing",
                "spoken_text": "Each container in the cluster follows the same pipeline route.",
                "start_sec": 4.0,
                "cut_sec": 8.0,
            },
            {
                "headline": "Database write",
                "spoken_text": "The database stores the tool call after the server finishes.",
                "start_sec": 8.0,
                "cut_sec": 12.0,
            },
            {
                "headline": "Why this matters",
                "spoken_text": "This is why architecture decides whether the system stays fast.",
                "start_sec": 12.0,
                "cut_sec": 16.0,
            },
        ]
        planned = plan(
            "job-motion-1",
            "Cloud agent architecture",
            scenes,
            facts={"excerpt": "General architecture explanation without code.", "source": "https://example.org/arch"},
        )
        families = [shot["component"].split("/")[0] for shot in planned["shots"]]
        type_count = sum(1 for family in families if family == "type")
        self.assertLessEqual(type_count, 1, families)
        self.assertGreaterEqual(sum(1 for family in families if family != "type"), 3, families)
        for shot in planned["shots"]:
            self.assertEqual(len(shot["labels"]), 3)
            self.assertTrue(all(len(label) <= 14 for label in shot["labels"]))
            self.assertNotIn(
                shot["component"],
                {"dev/diff", "dev/tree", "dev/terminal", "dev/editor"},
            )
        families = [shot["component"].split("/")[0] for shot in planned["shots"]]
        for prev, curr in zip(families, families[1:]):
            if prev not in {"data", "dev"} and curr not in {"data", "dev"}:
                self.assertNotEqual(prev, curr, families)
        for shot in planned["shots"][1:]:
            self.assertNotEqual(shot["transition"], "cut")

    def test_unverified_dev_falls_back_to_diagram_not_fake_code(self) -> None:
        from worker.fetchup_motion import plan

        scenes = [
            {
                "headline": "GitHub repository",
                "spoken_text": "Developers look at code inside a directory and wonder why builds stall.",
                "start_sec": 0.0,
                "cut_sec": 4.0,
            }
        ]
        planned = plan(
            "job-motion-2",
            "Git Stash",
            scenes,
            facts={"excerpt": "General explanation without code.", "source": "https://example.org/doc"},
        )
        component = planned["shots"][0]["component"]
        self.assertFalse(component.startswith("dev/"), component)
        self.assertFalse(component.startswith("data/"), component)

    def test_paint_is_diagram_first_for_both_aspects(self) -> None:
        script = r"""
import { paint } from './remotion/src/fetchup.js';
import assert from 'node:assert/strict';

const shot = {
  component: 'iso/chain',
  labels: ['AGENT', 'QUEUE', 'STORE'],
  headline: 'Watch The Request Move',
  seed: 11,
  camera: 'push',
  transition: 'cut',
  cue: 0.45,
  start: 2,
  duration: 4,
  motionFirst: true,
  purpose: 'process',
};

for (const wide of [false, true]) {
  const svg = paint(shot, 0.55, wide);
  assert.ok(svg.includes('motion-headline'));
  assert.ok(svg.includes('AGENT') && svg.includes('QUEUE'));
  assert.ok(!svg.includes('NaN') && !svg.includes('undefined'));
  const headlineSizes = [...svg.matchAll(/class="motion-headline"[\s\S]*?font-size="([0-9.]+)"/g)];
  assert.ok(headlineSizes.length >= 1, 'missing supporting headline');
  const sizes = [...svg.matchAll(/<g class="motion-headline">[\s\S]*?<\/g>/g)][0][0]
    .match(/font-size="([0-9.]+)"/g)
    .map(x => Number(x.replace(/\D/g, '')));
  const maxHead = Math.max(...sizes);
  assert.ok(maxHead <= 52, `headline still dominates the frame: ${maxHead}`);
  const kicker = svg.match(/HOW IT WORKS<\/text>/);
  assert.ok(kicker, 'missing kicker');
  const header = svg.match(/<g class="motion-headline"><g transform="translate\(([-\d.]+) ([-\d.]+)\)/);
  const kickerTag = (svg.match(/<text[^>]*>HOW IT WORKS<\/text>/) || [])[0] || '';
  const kickerLocal = Number((kickerTag.match(/y="([^"]+)"/) || [])[1]);
  assert.ok(header && Number.isFinite(kickerLocal), 'kicker transform missing');
  const kickerY = Number(header[2]) + kickerLocal;
  const ruleY = wide ? 148 : 168;
  assert.ok(kickerY - ruleY >= 22, `kicker overlaps rule: kicker=${kickerY} rule=${ruleY}`);
  assert.ok(svg.includes('stroke-dashoffset'), 'connectors should draw on');
}
console.log('MOTION_PAINT_OK');
"""
        res = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr or res.stdout)
        self.assertIn("MOTION_PAINT_OK", res.stdout)

    def test_longform_shot_prefers_paint_over_text_cards(self) -> None:
        src = (ROOT / "remotion" / "src" / "InsiderForceLongform.tsx").read_text(encoding="utf-8")
        self.assertIn("Motion-first long-form", src)
        self.assertIn("dangerouslySetInnerHTML={{ __html: motionSvg }}", src)
        self.assertNotIn("if (s.visual)", src)

    def test_dependency_pins_remain_intact(self) -> None:
        req = (ROOT / "worker" / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("faster-whisper==1.2.1", req)
        self.assertIn("av==18.1.1", req)


if __name__ == "__main__":
    unittest.main()
