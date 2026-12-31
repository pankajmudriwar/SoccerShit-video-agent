"""
Automated Pre-Publish QA Gate (`worker/qa_gate.py`).
Runs after final MP4 muxing and before setting `status = 'awaiting_review'`:
1. Audio & Duration checks via ffprobe/ffmpeg (duration window, audio sync, -17..-11 LUFS, peak < -0.5 dBTP, non-silent outro BGM).
2. Visual frame sanity checks via ffmpeg + Pillow (4 evenly spaced frames, stddev > 8.0, plus capture asset sanity).
3. Returns a structured `qa_report` dict saved into `storyboard_json.meta.qa_report`.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional


def _probe_duration(media_path: Path) -> float:
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if res.returncode != 0 or not res.stdout.strip():
        raise RuntimeError(f"QA Gate: ffprobe failed on {media_path.name}: {res.stderr[-200:]}")
    return float(res.stdout.strip())


def _measure_loudnorm(media_path: Path) -> Dict[str, float]:
    res = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(media_path),
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    stderr = res.stderr or ""
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr, re.DOTALL)
    if not m:
        return {"lufs": -99.0, "true_peak_db": -99.0}
    data = json.loads(m.group(0))
    try:
        lufs = float(data.get("input_i", -99.0))
    except Exception:
        lufs = -99.0
    try:
        tp = float(data.get("input_tp", -99.0))
    except Exception:
        tp = -99.0
    return {"lufs": round(lufs, 2), "true_peak_db": round(tp, 2)}


def _measure_outro_mean_db(media_path: Path, duration_sec: float) -> float:
    start_t = max(0.0, duration_sec - 3.5)
    end_t = max(start_t + 0.38, duration_sec - 0.8)
    window_t = max(0.38, min(2.70, end_t - start_t))
    res = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{start_t:.2f}",
            "-i",
            str(media_path),
            "-t",
            f"{window_t:.2f}",
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", res.stderr or "")
    return float(m.group(1)) if m else -99.0


_BANNED_SAAS_LEAK_TOKENS = (
    "Open-Source Stack",
    "Local Execution",
    "Zero Cloud Lock",
    "Direct Tool Access",
    "Task Run Limits",
    "Paid Seat Lock",
    "Cloud Latency",
    "Pay Cloud SaaS",
    "Self-Host Security",
    "OPEN SOURCE $0",
    "benchmark.local",
    "SELF-HOST",
    "CLOUD: Capped",
    "Main Takeaway",
    "Core Highlight",
    "Key Shift",
    "$XX",
    "$XXX",
    "Lorem ipsum",
    "Preview only",
    "sample text",
    "[INSERT",
    "insert link",
    "example.com",
    "open-source/repo",
    "github.com/open-source",
    "github.com/open-stack",
    "mail.agent.local",
    "security.local",
    "88% Zapier",
    "1200ms vs 45ms",
    "4.2s -> 0.04s",
)

_GENUINE_PLACEHOLDER_RE = re.compile(r"\b(?:TBD|TODO|PLACEHOLDER)\b", re.IGNORECASE)

_VISUAL_PROMISE_PATTERNS = (
    (
        "stdout",
        re.compile(r"\b(?:look at this (?:command|terminal) output|watch this terminal output|look at this stdout|look at this output)\b", re.IGNORECASE),
    ),
    (
        "split_comparison",
        re.compile(r"\b(?:look at this split[\s-]screen|in this split[\s-]screen|look at this side[\s-]by[\s-]side)\b", re.IGNORECASE),
    ),
    (
        "simulation_or_demo",
        re.compile(r"\b(?:look at this simulation|watch this simulation|look at this live demo|watch this live demo)\b", re.IGNORECASE),
    ),
)


def check_visual_promise_sync(scenes: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """
    Flag narration lines that promise a specific visual artifact (command output, split screen,
    simulation/live demo) when no verified screenshot, stdout capture, or rendered comparison is bound.
    """
    mismatches: List[Dict[str, str]] = []
    for idx, sc in enumerate(scenes, start=1):
        sid = str(sc.get("scene_id") or f"scene{idx}")
        spoken = str(sc.get("spoken_text") or "")
        if not spoken:
            continue
        sc_html = str(sc.get("html_content") or "")
        grammar = str(sc.get("visual_grammar") or "").lower()
        has_capture = bool(
            sc.get("has_verified_screenshot")
            or sc.get("web_image_filename")
            or ("./assets/captures/" in sc_html)
            or ("./assets/web_scene_" in sc_html)
        )
        has_stdout = bool(
            sc.get("has_stdout_capture")
            or sc.get("stdout_capture")
            or has_capture
            or (
                grammar in ("terminal_command_runner", "fetchup_dev_terminal", "fetchup_dev_editor", "context_command", "context_terminal")
                and bool(re.search(r"<pre\b|<code\b|❯|\$ ", sc_html))
            )
        )
        has_split = bool(
            sc.get("has_rendered_comparison")
            or grammar in (
                "vertical_split_comparison",
                "before_after_wipe_slider",
                "split_image_clash",
                "fetchup_documentary_split",
                "context_compare",
            )
            or ("-before-panel" in sc_html and "-after-panel" in sc_html)
        )
        has_sim = bool(
            sc.get("has_verified_simulation")
            or has_capture
            or has_split
        )
        for kind, pat in _VISUAL_PROMISE_PATTERNS:
            m = pat.search(spoken)
            if not m:
                continue
            ok = (
                (kind == "stdout" and has_stdout)
                or (kind == "split_comparison" and has_split)
                or (kind == "simulation_or_demo" and has_sim)
            )
            if not ok:
                mismatches.append({
                    "scene_id": sid,
                    "promise": kind,
                    "phrase": m.group(0),
                })
    return mismatches


def evaluate_storyboard_semantics(storyboard: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Semantic leakage, emergency fallback, visual-promise sync, and single-word chop detection on storyboard_json.
    Returns {"penalty": int, "passed": bool, "warnings": List[str], "leaked_tokens": List[str], "visual_promise_mismatches": List[Dict[str, str]]}.
    """
    if not storyboard or not isinstance(storyboard, dict):
        return {"penalty": 0, "passed": True, "warnings": [], "leaked_tokens": [], "visual_promise_mismatches": []}

    scenes = storyboard.get("scenes") or []
    full_spoken = " ".join(str(s.get("spoken_text") or "") for s in scenes).lower()
    all_html = "\n".join(str(s.get("html_content") or "") for s in scenes)
    all_plain = re.sub(r"<[^>]+>", " ", all_html)
    all_plain = re.sub(r"\s+", " ", all_plain)

    warnings: List[str] = []
    penalty = 0
    passed = True
    leaked: List[str] = []

    if re.search(r"\bfetchup\.(?!xyz\b)[a-z]+", all_plain, re.I):
        leaked.append("incorrect FetchUp domain")
    for scene in scenes:
        if "start_sec" not in scene or "end_sec" not in scene:
            continue
        cues = [(scene.get("cues") or {}).get(f"c{i}") for i in range(1, 5)]
        if not str(scene.get("spoken_text") or "").strip() or (
            all(t is not None for t in cues)
            and not scene["start_sec"] <= cues[0] < cues[1] < cues[2] < cues[3] < scene["end_sec"]
        ):
            passed = False
            penalty += 25
            warnings.append(f"Invalid narration or timing in {scene.get('scene_id')}")
    for tok in _BANNED_SAAS_LEAK_TOKENS:
        if tok.lower() in all_plain.lower() and tok.lower() not in full_spoken:
            leaked.append(tok)

    for m in _GENUINE_PLACEHOLDER_RE.finditer(all_plain):
        tok = m.group(0)
        if tok.lower() not in full_spoken and tok not in leaked:
            leaked.append(tok)

    if leaked:
        penalty += 50
        passed = False
        warnings.append(f"CRITICAL: leaked_placeholder_text ({', '.join(leaked[:5])})")

    vp_mismatches = check_visual_promise_sync(scenes)
    if vp_mismatches:
        penalty += 15 * len(vp_mismatches)
        sample = ", ".join(f"{x['scene_id']}:{x['promise']}" for x in vp_mismatches[:4])
        warnings.append(f"warning: visual_promise_mismatch ({sample})")

    gmr = storyboard.get("gen_motion_report") or (storyboard.get("meta") or {}).get("gen_motion_report") or {}
    if isinstance(gmr, dict) and gmr:
        em_cnt = int(gmr.get("emergency_fallback_count") or 0)
        bespoke_cnt = int(gmr.get("bespoke_count") or 0)
        total_sc = max(1, int(gmr.get("attempted_count", len(scenes))))
        is_swiss = (storyboard.get("render_style") == "swiss_studio")
        if is_swiss and (bespoke_cnt < min(4, total_sc) or (bespoke_cnt / total_sc) < 0.70):
            penalty += 50
            passed = False
            reasons = gmr.get("rejection_reasons") or []
            warnings.append(
                f"CRITICAL: low_bespoke_ratio (bespoke={bespoke_cnt}/{total_sc}, emergency={em_cnt}, reasons={reasons[:3]})"
            )
        elif em_cnt >= 2:
            penalty += 20
            reasons = gmr.get("rejection_reasons") or []
            warnings.append(f"warning: high_template_fallback (emergency={em_cnt}, bespoke={bespoke_cnt}, reasons={reasons[:3]})")

    # Single-word chop detection: 3 consecutive 1-word items matching consecutive words in spoken_text
    chop_found = False
    for sc in scenes:
        sc_html = str(sc.get("html_content") or "")
        sc_spoken = [w.strip(".,!?;:\"'").lower() for w in str(sc.get("spoken_text") or "").split() if w.strip(".,!?;:\"'")]
        if len(sc_spoken) < 3:
            continue
        # Extract text inside common card/list items
        items = re.findall(r'<div[^>]*class="[^"]*(?:swiss-cascade-item|swiss-check-row|swiss-phone-title)[^"]*"[^>]*>(.*?)</div>', sc_html, flags=re.DOTALL)
        plain_items = [re.sub(r"<[^>]+>", " ", it).strip() for it in items]
        for idx_i in range(len(plain_items) - 2):
            trip = [re.sub(r"[^a-z0-9]", "", plain_items[idx_i + k].lower()) for k in range(3)]
            if all(len(t) >= 2 and " " not in plain_items[idx_i + k].strip() for k, t in enumerate(trip)):
                for s_i in range(len(sc_spoken) - 2):
                    if [re.sub(r"[^a-z0-9]", "", sc_spoken[s_i + k]) for k in range(3)] == trip:
                        chop_found = True
                        break
            if chop_found:
                break
        if chop_found:
            break
    if chop_found:
        penalty += 15
        warnings.append("warning: single_word_chop")

    # Chopped n-gram / dangling stop-word bullet check
    _DANGLING_BULLET_ENDINGS = {"of", "the", "to", "had", "for", "your", "is", "this", "that"}
    ngram_chop_found = False
    for sc in scenes:
        sc_html = str(sc.get("html_content") or "")
        raw_items = re.findall(
            r'<div[^>]*class="[^"]*(?:swiss-cascade-item|swiss-check-row|swiss-phone-title)[^"]*"[^>]*>(.*?)</div>',
            sc_html,
            flags=re.DOTALL,
        )
        raw_items.extend(re.findall(r"<li[^>]*>(.*?)</li>", sc_html, flags=re.DOTALL))
        bullet_texts = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", it)).strip() for it in raw_items]
        bullet_texts = [b for b in bullet_texts if b]
        for b in bullet_texts:
            b_words = [w.strip(".,!?;:\"'").lower() for w in b.split() if w.strip(".,!?;:\"'")]
            if b_words and b_words[-1] in _DANGLING_BULLET_ENDINGS:
                ngram_chop_found = True
                break
        if ngram_chop_found:
            break
        for i in range(len(bullet_texts)):
            w1 = {w.strip(".,!?;:\"'").lower() for w in bullet_texts[i].split() if len(w.strip(".,!?;:\"'")) >= 2}
            if len(w1) < 2:
                continue
            for j in range(i + 1, len(bullet_texts)):
                w2 = {w.strip(".,!?;:\"'").lower() for w in bullet_texts[j].split() if len(w.strip(".,!?;:\"'")) >= 2}
                if len(w2) < 2:
                    continue
                if len(w1 & w2) / min(len(w1), len(w2)) > 0.60:
                    ngram_chop_found = True
                    break
            if ngram_chop_found:
                break
        if ngram_chop_found:
            break
    if ngram_chop_found:
        penalty += 15
        warnings.append("warning: chopped_ngram_bullets")

    return {"penalty": penalty, "passed": passed, "warnings": warnings, "leaked_tokens": leaked}


def run_pre_publish_qa(
    mp4_path: Path,
    master_audio_path: Optional[Path] = None,
    assets_dir: Optional[Path] = None,
    tts_engine: str = "",
    min_dur: float = 28.0,
    max_dur: float = 65.0,
    storyboard: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Validate rendered MP4 audio, duration, and visual frames.
    Raises RuntimeError on critical defects (missing/corrupt MP4, silent audio, blank frames).
    """
    if not mp4_path.exists() or mp4_path.stat().st_size < 10_000:
        raise RuntimeError(f"QA Gate failed: MP4 missing or too small ({mp4_path})")

    warnings: List[str] = []
    checks: Dict[str, Any] = {}
    score = 100

    mp4_dur = round(_probe_duration(mp4_path), 2)
    checks["duration_sec"] = mp4_dur
    if mp4_dur < min_dur or mp4_dur > max_dur:
        warnings.append(f"Duration {mp4_dur:.2f}s outside target {min_dur:.0f}-{max_dur:.0f}s")
        score -= 8

    if master_audio_path and master_audio_path.exists():
        aud_dur = round(_probe_duration(master_audio_path), 2)
        sync_delta = round(abs(mp4_dur - aud_dur), 2)
        checks["audio_sync_delta_sec"] = sync_delta
        if sync_delta > 0.35:
            warnings.append(f"Audio/video duration delta {sync_delta:.2f}s > 0.35s")
            score -= 10

    loud = _measure_loudnorm(mp4_path)
    lufs = loud["lufs"]
    tp = loud["true_peak_db"]
    checks["lufs"] = lufs
    checks["true_peak_db"] = tp
    checks["true_peak_target_db"] = -1.0

    if lufs < -40.0:
        raise RuntimeError(f"QA Gate failed: Audio track is silent ({lufs:.1f} LUFS)")
    if lufs < -17.0 or lufs > -11.0:
        warnings.append(f"Loudness {lufs:.1f} LUFS outside -17..-11 LUFS target")
        score -= 8
    if tp > -1.0:
        warnings.append(f"True peak {tp:.2f} dBFS exceeds -1.0 dBFS headroom target")
        score -= 6

    outro_db = _measure_outro_mean_db(mp4_path, mp4_dur)
    checks["outro_mean_db"] = round(outro_db, 2)
    if outro_db < -55.0:
        warnings.append(f"Outro BGM quiet ({outro_db:.1f} dB)")
        score -= 5

    from PIL import Image, ImageStat

    # Dedicated Frame-0 scroll-stopper check at t = 0.12s
    with tempfile.TemporaryDirectory() as tmp_f0:
        f0_png = Path(tmp_f0) / "frame0.png"
        subprocess.run(
            ["ffmpeg", "-y", "-ss", "0.12", "-i", str(mp4_path), "-vframes", "1", str(f0_png)],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if f0_png.exists():
            with Image.open(f0_png) as im0:
                f0_std = round(max(ImageStat.Stat(im0.convert("RGB")).stddev), 2)
                checks["frame0_stddev"] = f0_std
                if f0_std <= 4.0:
                    raise RuntimeError(f"QA Gate failed: Frame 0 (t=0.12s) is blank/solid (stddev={f0_std})")
                if f0_std < 10.0:
                    warnings.append(f"Frame 0 (t=0.12s) nearly blank (stddev={f0_std} < 10.0)")
                    score -= 10

    # Visual frame sanity checks (4 evenly spaced frames)
    frame_stds: List[float] = []
    with tempfile.TemporaryDirectory() as tmp_frames:
        tmp_dir = Path(tmp_frames)
        for idx, frac in enumerate((0.12, 0.38, 0.65, 0.88), start=1):
            ts = round(max(0.1, mp4_dur * frac), 2)
            out_png = tmp_dir / f"f_{idx}.png"
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(mp4_path), "-vframes", "1", str(out_png)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if not out_png.exists():
                raise RuntimeError(f"QA Gate failed: Could not extract frame at {ts:.2f}s")
            with Image.open(out_png) as im:
                stat = ImageStat.Stat(im.convert("RGB"))
                std_max = round(max(stat.stddev), 2)
                frame_stds.append(std_max)
                if std_max <= 8.0:
                    raise RuntimeError(f"QA Gate failed: Blank/solid frame detected at {ts:.2f}s (stddev={std_max})")

    checks["frame_stddev_min"] = min(frame_stds) if frame_stds else 0.0

    # Harvested scroll capture sanity
    if assets_dir and (assets_dir / "captures").exists():
        for cap_file in sorted((assets_dir / "captures").glob("*.jpg")):
            if cap_file.stat().st_size < 10_000:
                warnings.append(f"Capture {cap_file.name} unusually small")
                score -= 4
                continue
            with Image.open(cap_file) as im:
                stat = ImageStat.Stat(im.convert("RGB"))
                if max(stat.stddev) <= 8.0:
                    raise RuntimeError(f"QA Gate failed: Blank capture image {cap_file.name}")

    sem = evaluate_storyboard_semantics(storyboard)
    score -= sem["penalty"]
    warnings.extend(sem["warnings"])
    if sem["leaked_tokens"]:
        checks["leaked_placeholder_tokens"] = sem["leaked_tokens"]

    if tts_engine and tts_engine.startswith("edge-tts"):
        warnings.append("Emergency voice fallback. Listen before publishing.")
    score = max(0, min(100, score))
    passed = bool(sem["passed"] and score >= 60)
    report = {
        "passed": passed,
        "score": score,
        "tts_engine": tts_engine or "unknown",
        "duration_sec": mp4_dur,
        "lufs": lufs,
        "true_peak_db": tp,
        "warnings": warnings,
        "checks": checks,
    }
    print(
        f"[QAGate] {'PASSED' if passed else 'REVIEW_REQUIRED'} score={score}/100 | "
        f"dur={mp4_dur:.2f}s | lufs={lufs:.1f} | true_peak_db={tp:.2f} | "
        f"engine={report['tts_engine']} | warnings={len(warnings)}"
    )
    return report
