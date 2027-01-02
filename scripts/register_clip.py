#!/usr/bin/env python3
"""Register one MP4 into the tech-3d-clips-v1 clip library manifest.

Dry-run is the default. Pass --upload to run:
  gh release upload tech-3d-clips-v1 <file> clip_library_manifest.json --clobber
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

RELEASE_TAG = "tech-3d-clips-v1"
DEFAULT_MANIFEST_URL = (
    "https://github.com/pankajmudriwar/SoccerShit-video-agent/"
    f"releases/download/{RELEASE_TAG}/clip_library_manifest.json"
)
SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe_mp4(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise SystemExit(f"MP4 not found: {path}")
    res = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=codec_type,width,height,avg_frame_rate,nb_frames",
            "-show_entries", "format=duration",
            "-of", "json",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise SystemExit(f"ffprobe could not read a video stream from {path}: {res.stderr[-400:]}")
    payload = json.loads(res.stdout or "{}")
    streams = payload.get("streams") or []
    if not streams or streams[0].get("codec_type") != "video":
        raise SystemExit(f"No readable video stream in {path}")
    duration = float((payload.get("format") or {}).get("duration") or 0.0)
    if duration <= 0:
        raise SystemExit(f"MP4 duration must be > 0: {path}")
    width = int(streams[0].get("width") or 0)
    height = int(streams[0].get("height") or 0)
    return {"duration_sec": duration, "width": width, "height": height}


def orientation_warning(width: int, height: int, orientation: str) -> Optional[str]:
    if width <= 0 or height <= 0:
        return "Could not read resolution; skipping aspect check."
    aspect = width / height
    if orientation == "9:16" and aspect > 0.7:
        return f"Resolution {width}x{height} does not look like 9:16."
    if orientation == "16:9" and aspect < 1.4:
        return f"Resolution {width}x{height} does not look like 16:9."
    return None


def load_manifest(path: Path, manifest_url: str) -> Dict[str, Any]:
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        req = urllib.request.Request(manifest_url, headers={"User-Agent": "reelshort-register-clip/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("clips"), list):
        raise SystemExit("Manifest JSON missing 'clips' list")
    return data


def upsert_clip(manifest: Dict[str, Any], entry: Dict[str, Any]) -> Dict[str, Any]:
    """Replace one clip_id or append it. Every other existing entry is kept verbatim."""
    clips: List[Any] = list(manifest.get("clips") or [])
    replaced = False
    out: List[Any] = []
    for item in clips:
        if isinstance(item, dict) and str(item.get("clip_id") or "") == entry["clip_id"]:
            out.append(entry)
            replaced = True
        else:
            out.append(item)
    if not replaced:
        out.append(entry)
    manifest["clips"] = out
    manifest["clip_count"] = len(out)
    manifest["release_tag"] = manifest.get("release_tag") or RELEASE_TAG
    return manifest


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Register a clip into tech-3d-clips-v1.")
    parser.add_argument("--file", required=True, help="Path to the MP4")
    parser.add_argument("--id", required=True, help="Clip slug")
    parser.add_argument("--keywords", required=True, help="Comma-separated keywords")
    parser.add_argument("--orientation", required=True, choices=("9:16", "16:9"))
    parser.add_argument("--title", required=True, help="Human label")
    parser.add_argument("--manifest", default="clip_library_manifest.json")
    parser.add_argument("--manifest-url", default=DEFAULT_MANIFEST_URL)
    parser.add_argument("--upload", action="store_true", help="Upload MP4 and manifest to the GitHub release")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    clip_id = str(args.id).strip().lower()
    if not SAFE_ID.match(clip_id):
        raise SystemExit("--id must be a lowercase slug: letters, digits, underscore, hyphen")
    mp4 = Path(args.file).expanduser().resolve()
    probe = probe_mp4(mp4)
    warn = orientation_warning(probe["width"], probe["height"], args.orientation)
    if warn:
        print(f"WARNING: {warn}", file=sys.stderr)
    digest = sha256_file(mp4)
    keywords = [part.strip().lower() for part in str(args.keywords).split(",") if part.strip()]
    if not keywords:
        raise SystemExit("--keywords must include at least one keyword")

    manifest_path = Path(args.manifest).expanduser().resolve()
    manifest = load_manifest(manifest_path, args.manifest_url)
    entry = {
        "clip_id": clip_id,
        "title": str(args.title).strip(),
        "keywords": keywords,
        "orientation": args.orientation,
        "duration_sec": round(float(probe["duration_sec"]), 3),
        "width": probe["width"],
        "height": probe["height"],
        "sha256": digest,
        "size_bytes": mp4.stat().st_size,
        "url": (
            "https://github.com/pankajmudriwar/SoccerShit-video-agent/"
            f"releases/download/{RELEASE_TAG}/{clip_id}.mp4"
        ),
    }
    upsert_clip(manifest, entry)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"sha256={digest}")
    print(f"manifest={manifest_path}")
    next_cmd = (
        f"gh release upload {RELEASE_TAG} {mp4} {manifest_path} --clobber"
    )
    if args.upload:
        subprocess.run(
            ["gh", "release", "upload", RELEASE_TAG, str(mp4), str(manifest_path), "--clobber"],
            check=True,
        )
        print(f"uploaded {clip_id} to {RELEASE_TAG}")
    else:
        print("dry-run: release upload skipped")
        print(f"next: {next_cmd}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
