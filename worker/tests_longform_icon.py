"""Exercise the director → compiled props → Remotion schema boundary without network calls."""
import json
import subprocess
import unittest
from pathlib import Path
from typing import get_args
from worker.longform_director import LongformBeatV5Schema, ArchetypeV5
from worker.longform_progression import validate_geometry, PURPOSE, PRO
from worker.compile_micro_beats import compile_micro_beats, validate_micro_beats

SOURCE = "40 servers, 0 idle. Of 12 jobs, 3 became 7. Time in ms: 1 and 2. Input Queue Output"
ICON = dict(archetype="icon_array_analogy", headline="Every server is busy",
            kicker="Capacity", totalCount=40, idleCount=0, iconType="server",
            beforeLabel="Server pool", afterLabel="All active", contrastInvert=True,
            geometry_evidence=SOURCE, spoken_text="Every server is busy",
            cue_phrases=[dict(phrase="Every"), dict(phrase="busy",target_index=1)])
DATA = dict(icon_array_analogy=ICON, waffle_grid=dict(totalCount=12,before=3,after=7),
            isometric_stack=dict(variant="layers",items=["Input","Queue","Output"]),
            parallel_track=dict(unit="ms",tracks=[dict(label=k,segments=[1,2]) for k in "ABC"]),
            radial_map=dict(entries=[dict(label=k) for k in "ABC"]),
            ranked_pillars=dict(entries=[dict(label=k,value=v) for k,v in zip("ABC",[3,2,1])]),
            live_code_tdd=dict(entries=[dict(label=k) for k in ["def ok():","    return True","assert ok()"]]),
            scrubbing_timeline_ruler=dict(entries=[dict(label="Fixture",year=y) for y in range(2020,2023)]),
            animated_cta_card=dict(cta="review"))


def fixture(names):
    beats=[]
    for i,k in enumerate(names):
        d=dict(archetype=k,headline="Test",spoken_text="Every server is busy",
               cue_phrases=ICON["cue_phrases"],geometry_evidence=SOURCE)
        d.update(DATA.get(k,{}))
        if k not in PRO:
            d=LongformBeatV5Schema.model_validate(d).model_dump()
        validate_geometry(d,SOURCE)
        beats.append(dict(d,start_sec=i*4,end_sec=i*4+4))
    p=compile_micro_beats(dict(chapters=[dict(chapter_index=1,beats=beats)],
                               total_duration_sec=len(beats)*4),fps=24,finale_hold_sec=0)
    validate_micro_beats(p)
    return p


class IconContract(unittest.TestCase):
    def test_registry(self):
        self.assertEqual(set(get_args(ArchetypeV5)) | set(PRO),set(PURPOSE))
        p=fixture(list(PURPOSE))
        self.assertEqual([s["archetype"] for s in p["scenes"]],list(PURPOSE))
        subprocess.run(["node","scripts/test-geometry.mjs","--compiled"],input=json.dumps(p),
                       text=True,check=True,cwd=Path(__file__).resolve().parents[1]/"remotion")

    def test_limits(self):
        for kind in ("chef","chip","user","server","node"):
            validate_geometry(dict(ICON,iconType=kind,totalCount=12,idleCount=12),SOURCE)
        for field,values in dict(totalCount=[None,11,41,12.5,True],idleCount=[None,-1,41],
                                 iconType=["missing"],geometry_evidence=["incorrect"]).items():
            for value in values:
                with self.assertRaisesRegex(ValueError,field):
                    validate_geometry(dict(ICON,**{field:value}),SOURCE)
        old=dict(ICON)
        old["icon"]=old.pop("iconType")
        old["total_count"]=old.pop("totalCount")
        self.assertEqual(LongformBeatV5Schema(**old).iconType,"server")
        with self.assertRaises(ValueError):
            LongformBeatV5Schema(**dict(old,iconType="chef"))

    def test_bounded_repair(self):
        from unittest.mock import patch
        from worker.longform_director import _validate_directed_geometry, StackFields, IconFields
        stack = dict(archetype="isometric_stack", variant=None, headline="Test",
                     items=["Input", "Queue", "Output"], spoken_text="Test")
        icon = dict(ICON, totalCount=None)
        chapters = [{"beats": [stack, icon]}]
        with patch("worker.longform_director._call_llm_with_retry", return_value=IconFields(**ICON)) as call:
            _validate_directed_geometry(chapters,SOURCE)
            self.assertEqual(stack["variant"],"layers")
            self.assertEqual(call.call_count,1)
            self.assertEqual(icon, ICON)
        stack["items"] = None
        with patch("worker.longform_director._call_llm_with_retry",
                   return_value=StackFields(variant="layers",items=["not supplied","Queue","Output"])) as call:
            _validate_directed_geometry(chapters,SOURCE)
            self.assertEqual(call.call_count,2)
            self.assertEqual(stack["archetype"], "story_metaphor_stage")
            self.assertIsNone(stack.get("items"))

    def test_source_selection(self):
        from worker.longform_director import _act_contract
        schema, choices = _act_contract("Act 4: Rust agents. Format: 6 min. Build v1.27")
        self.assertFalse({"icon_array_analogy","waffle_grid","parallel_track"} & set(choices))
        self.assertIn("isometric_stack",choices)
        with self.assertRaises(ValueError):
            schema.model_validate(dict(beats=[ICON]*5))
        _, allowed = _act_contract("12 servers, 0 idle. Reduced from 7 to 3 of 12 total. Time 2 ms, 3 ms, 4 ms.")
        self.assertEqual(set(allowed),set(get_args(ArchetypeV5)))

    def test_mixed_units_are_not_parallel_tracks(self):
        from worker.longform_director import _act_contract
        for line in ("1.27 ms warm (1.33 ms cold, 4.1 MiB peak RSS), idle 15.1 MiB",
                     "1.27 ms warm, 1.33 ms cold, 4 seconds overall"):
            self.assertNotIn("parallel_track", _act_contract(line)[1])
        self.assertIn("parallel_track", _act_contract("1.27 ms warm, 1.33 ms cold, 4.10 ms overall")[1])

    def test_source_stack_correction(self):
        from worker.longform_director import _validate_directed_geometry, _stack_patch
        s = dict(archetype="isometric_stack", headline="Server components",
                 spoken_text="Check the components",variant="layers",
                 items=["CLI","Ratatui TUI","Tauri v2 Desktop","Daemon Engine"])
        source = "CLI, Ratatui, Tauri and daemon"
        schema = _stack_patch(s,source)
        with self.assertRaises(ValueError):
            schema(variant="layers",items=["CLI","Ratatui","Unknown"])
        _validate_directed_geometry([{"beats":[s]}],source)
        self.assertEqual(s["items"],["CLI","Ratatui","Tauri","daemon"])
