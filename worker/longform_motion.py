"""Single decode, bounded-memory, caption-independent V4 motion analysis."""

from worker.longform_toolkit import PRO
import subprocess
from PIL import Image, ImageChops, ImageStat


def samples(path, mask, step):
    # Select actual timestamps, without fps-filter midpoint phase shift.
    w, h = 640, 360
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-threads",
        "2",
        "-i",
        str(path),
        "-an",
        "-vf",
        f"select='gte(t,selected_n*{step}-.0001)',scale={w}:{h}",
        "-fps_mode",
        "passthrough",
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        "-",
    ]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        while True:
            data = proc.stdout.read(w * h * 3)
            if not data:
                break
            if len(data) != w * h * 3:
                raise ValueError("Incomplete frame")
            yield Image.frombytes("RGB", (w, h), data).crop(
                (0, 0, w, round(h * (1 - mask)))
            )
        if proc.wait():
            raise ValueError("Motion decode failed")


def diff(a, b):
    return round(sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3, 4)


def measure(a, b, box):
    # Pool only high-contrast changes into local cells. Codec noise and HUD
    # changes must not count as target execution.
    delta = ImageChops.difference(a.crop(box), b.crop(box)).convert("L")
    mask = delta.point([0] * 16 + [255] * 240)
    cells = mask.resize((20, 10), Image.Resampling.BOX)
    return dict(
        mean=round(ImageStat.Stat(delta).mean[0], 4),
        local=cells.getextrema()[1],
        area=mask.histogram()[255],
    )


def analyse(frames, props=None, step=0.25, interval=2, nominal=1.5):
    props = props or {}
    scenes = props.get("scenes", [])
    fps = props.get("fps", 24)
    issues, windows, rows = [], [], []
    prev = anchor = None
    idx = 0
    std = 0
    low = 0
    for k, im in enumerate(frames):
        t = round(k * step, 4)
        frame = round(t * fps)
        while idx + 1 < len(scenes) and scenes[idx + 1]["startFrame"] <= frame:
            idx += 1
        s = scenes[idx] if scenes else {}
        box = (12, 38, 628, im.height)
        stat = ImageStat.Stat(im.crop(box).convert("L"))
        if not k:
            std = round(stat.stddev[0], 2)
            anchor = prev = im
        if stat.stddev[0] < 5 or stat.mean[0] < 10:
            issues.append(f"CRITICAL FAILURE blank frame at {t}s")
        if not k:
            continue
        transition = (
            idx > 0
            and frame - round(step * fps)
            < s["startFrame"] + scenes[idx - 1]["transitionOutFrames"]
        )
        pro = s.get("archetype") in PRO
        geometric = pro or s.get("archetype") in (
            "waffle_grid",
            "parallel_track",
            "icon_array_analogy",
            "isometric_stack",
        )
        # Geometric diagrams live on the right, vector focus cues on the left.
        # Neither a moving camera on the right nor a caption is evidence of cue execution.
        roi = (258 if pro else 290, 45, 628, im.height) if geometric else box
        m = measure(prev, im, roi)
        if geometric:
            m["mean"] = round(diff(prev.crop(box), im.crop(box)), 4)
        focus = bool(props.get("motion") and s.get("focusWords") and not geometric)
        target = measure(prev, im, (25, 183, 286, im.height)) if focus else m
        visual = s.get("visual")
        if visual and not geometric:
            # Follow the actual data reveal, excluding the moving rule above each row.
            cues = s["micro_beats"]
            k0 = max(0,sum(b["frame"] < frame for b in cues)-1)
            stop = cues[k0+1]["frame"] if k0+1<len(cues) else s["startFrame"]+s["durationInFrames"]-s["transitionOutFrames"]
            u = max(0,min(1,(frame-step*fps/2-cues[k0]["frame"])/max(1,stop-cues[k0]["frame"])))
            if cues[k0]["intensity"]=="punch":
                u = u*u*(3-2*u)
            if visual.get("statementLayout"):
                # Statement text is centered in the 1920x1080 safe area
                # (left/right 120, top 150, bottom 210). Samples are 640x360
                # with the caption band already cropped.
                region = (40, 50, 600, min(290, im.height))
            else:
                n = max(1, len(visual.get("rows") or []))
                j = min(n-1,int((k0+u)*n/len(cues)))
                if visual["layout"]=="split":
                    region=(280,66+j*51,604,113+j*51)
                elif visual["kind"] in ("architecture","process","history","metric","comparison"):
                    region=(36+j*566//n,145,36+(j+1)*566//n,261)
                else:
                    region=(36,107+j*43,598,155+j*43)
            target = measure(prev,im,region)
        flash = m["area"] > 0.66 * (roi[2] - roi[0]) * (roi[3] - roi[1])
        active = not transition and not flash and m["local"] >= 5 and m["area"] >= 24
        executed = active and target["local"] >= 5 and target["area"] >= 24
        hold = s.get("readingHoldFrames", 0)
        reading = bool(
            hold
            and s.get("purpose") in ("read", "compare")
            and 0 < hold <= fps
            and s["startFrame"]
            + s["durationInFrames"]
            - s["transitionOutFrames"]
            - hold
            <= frame
        )
        low = 0 if active or transition else low + step
        rows.append(
            dict(
                t=t,
                scene=idx,
                active=active,
                low=low,
                reading=reading,
                transition=transition,
                flash=flash,
                target=executed,
                **m,
            )
        )
        if not transition and flash:
            issues.append(f"CRITICAL FAILURE global flash at {t}s")
        if low >= 2 and low - step < 2:
            issues.append(f"CRITICAL FAILURE frozen through {t}s")
        if k % round(interval / step) == 0:
            windows.append(
                window(
                    rows[-round(interval / step) :], anchor, im, step, nominal, issues
                )
            )
            anchor = im
        prev = im
    tail = len(rows) % round(interval / step)
    if tail:
        windows.append(window(rows[-tail:], anchor, prev, step, nominal, issues))
    if rows and not any(r["active"] for r in rows):
        issues.append("CRITICAL FAILURE no non-transition motion")
    if not rows:
        issues.append("CRITICAL FAILURE missing samples")
    if (
        props.get("durationInFrames")
        and len(rows) * step + step + 1 / fps < props["durationInFrames"] / fps
    ):
        issues.append("CRITICAL FAILURE truncated video")
    beats = []
    for j, s in enumerate(scenes):
        group = [r for r in rows if r["scene"] == j and not r["transition"]]
        end = s["startFrame"] + s["durationInFrames"] - s["transitionOutFrames"]
        for b, nxt in zip(s["micro_beats"], s["micro_beats"][1:] + [{"frame": end}]):
            part = [
                r for r in group if b["frame"] < round(r["t"] * fps) <= nxt["frame"]
            ]
            expects_focus = (
                bool(s.get("focusWords", [])[b["target_index"]])
                if s.get("focusWords")
                else False
            )
            count = sum(r["target" if expects_focus else "active"] for r in part)
            beats.append(
                dict(
                    scene=j,
                    target=b["target_index"],
                    frame=b["frame"],
                    samples=len(part),
                    active=count,
                )
            )
            if (
                len(part) >= 2 and not count and not all(r["reading"] for r in part)
            ) or not any(r["active"] for r in group):
                issues.append(
                    f"REPAIR REQUIRED scene {j} target {b['target_index']} at frame {b['frame']} missing progression"
                )
    return dict(
        {"pass": not issues},
        issues=issues,
        frame0_stddev=std,
        deltas=windows,
        min_delta=min((w["mean_delta"] for w in windows), default=0),
        sample_times=[0] + [r["t"] for r in rows],
        beats=beats,
        samples=rows,
    )


def window(rows, first, last, step, nominal, issues):
    endpoint = diff(first, last)
    scores = [r["mean"] for r in rows]
    start, end = round(rows[0]["t"] - step, 4), rows[-1]["t"]
    low = max(r["low"] for r in rows)
    count = sum(r["active"] for r in rows)
    eligible = sum(not (r["reading"] or r["transition"]) for r in rows)
    status = "PASS"
    if low >= 2 or any(r["flash"] and not r["transition"] for r in rows):
        status = "CRITICAL FAILURE"
    elif eligible >= 3 and (
        count < 2
        or (count == 2 and endpoint < 0.01 and low >= 0.75)
        or (low >= 1.5 and not any(r["reading"] for r in rows))
    ):
        status = "REPAIR REQUIRED"
        issues.append(f"{status} insufficient progression {start}-{end}s")
    elif endpoint < nominal:
        status = "MARGINAL"
    return dict(
        from_sec=start,
        to_sec=end,
        mean_delta=endpoint,
        peak=max(scores),
        average=round(sum(scores) / len(scores), 4),
        accumulated=round(sum(scores), 4),
        low_seconds=low,
        active=count,
        status=status,
    )
