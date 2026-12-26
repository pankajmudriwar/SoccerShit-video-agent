"""Subprocess-isolated Blender 3D runner with secret stripping, timeouts, disk bounds, and caching."""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from worker.blender3d import is_blender3d_enabled
from worker.blender3d.cache import RenderCache, validate_cached_entry
from worker.blender3d.schemas import RenderJobSpec, validate_job_spec

DRIVER_SCRIPT = Path(__file__).resolve().parent / "driver.py"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

# Secret environment variable prefixes/names that MUST NEVER leak into the Blender subprocess
SECRET_ENV_PATTERNS = (
    "SUPABASE",
    "GEMINI",
    "GOOGLE",
    "YOUTUBE",
    "ELEVENLABS",
    "CLOUDFLARE",
    "GITHUB_TOKEN",
    "GH_TOKEN",
    "API_KEY",
    "SECRET",
    "PASSWORD",
    "TOKEN",
    "CREDENTIAL",
    "PRIVATE_KEY",
    "WP_",
    "WORDPRESS",
)


def sanitize_subprocess_env(base_env: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Return a clean environment dictionary with secrets stripped for the Blender subprocess."""
    src = base_env if base_env is not None else dict(os.environ)
    clean: Dict[str, str] = {}
    for key, val in src.items():
        upper = key.upper()
        if any(pat in upper for pat in SECRET_ENV_PATTERNS):
            continue
        clean[key] = val
    # Enforce CPU-safe deterministic behavior
    clean["PYTHONDONTWRITEBYTECODE"] = "1"
    clean["OMP_NUM_THREADS"] = str(max(1, os.cpu_count() or 1))
    return clean


def detect_blender_binary(explicit: Optional[str] = None) -> str:
    binary = explicit or os.getenv("BLENDER_BIN") or shutil.which("blender")
    if not binary:
        raise FileNotFoundError("Blender binary not found on PATH (and BLENDER_BIN is unset).")
    return binary


def get_blender_version(blender_bin: Optional[str] = None) -> str:
    binary = detect_blender_binary(blender_bin)
    res = subprocess.run(
        [binary, "--version"],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
        env=sanitize_subprocess_env(),
    )
    m = re.search(r"Blender\s+([0-9]+\.[0-9]+(?:\.[0-9]+)?)", res.stdout or "")
    return m.group(1) if m else (res.stdout.splitlines()[0].strip() if res.stdout else "unknown")


def _dir_size_bytes(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for f in path.rglob("*"):
        if f.is_file():
            try:
                total += f.stat().st_size
            except OSError:
                pass
    return total


def verify_render_output(out_dir: Path, manifest_path: Path, expected_frames: int) -> Dict[str, Any]:
    """Validate manifest schema, exact frame count, PNG magic bytes, and path confinement."""
    if not manifest_path.is_file():
        raise RuntimeError(f"Missing render manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    actual_frames = int(manifest.get("total_frames", -1))
    if actual_frames != expected_frames:
        raise RuntimeError(f"Frame count mismatch: manifest={actual_frames} expected={expected_frames}")
    frame_files: List[str] = manifest.get("frame_files") or []
    if len(frame_files) != expected_frames:
        raise RuntimeError(f"frame_files length mismatch: {len(frame_files)} != {expected_frames}")

    root_resolved = out_dir.resolve()
    for rel in frame_files:
        fp = (out_dir / rel).resolve()
        if root_resolved not in fp.parents:
            raise RuntimeError(f"Path traversal detected in manifest frame: {rel!r}")
        if not fp.is_file():
            raise RuntimeError(f"Missing rendered frame PNG: {fp}")
        if fp.stat().st_size < 128:
            raise RuntimeError(f"Suspiciously tiny frame PNG ({fp.stat().st_size}B): {fp}")
        with fp.open("rb") as fh:
            if fh.read(8) != PNG_MAGIC:
                raise RuntimeError(f"Corrupt PNG header in frame: {fp}")
    return manifest


def _kill_process_group(proc: subprocess.Popen[str]) -> None:
    try:
        pgid = os.getpgid(proc.pid)
        os.killpg(pgid, signal.SIGTERM)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(pgid, signal.SIGKILL)
            proc.wait(timeout=5)
    except ProcessLookupError:
        pass


def build_blender_cmd(
    blender_bin: str,
    spec_path: Path,
    out_dir: Path,
    manifest_path: Path,
    driver_script: Path = DRIVER_SCRIPT,
    use_xvfb: bool = False,
    shot_id: Optional[str] = None,
) -> List[str]:
    """Build the strictly parameterized Blender CLI invocation (never --python-expr)."""
    cmd = [
        blender_bin,
        "--background",
        "--factory-startup",
        "--python-exit-code",
        "1",
        "--python",
        str(driver_script),
        "--",
        "--spec",
        str(spec_path),
        "--out",
        str(out_dir),
        "--manifest",
        str(manifest_path),
    ]
    if shot_id:
        cmd.extend(["--shot-id", shot_id])
    if use_xvfb and shutil.which("xvfb-run"):
        cmd = ["xvfb-run", "-a", "-s", "-screen 0 1080x1920x24"] + cmd
    return cmd


def run_blender_job(
    raw_spec: RenderJobSpec | Dict[str, Any],
    work_dir: Path,
    cache_dir: Optional[Path] = None,
    timeout_sec: float = 900.0,
    max_disk_mb: float = 2048.0,
    min_free_disk_mb: float = 512.0,
    blender_bin: Optional[str] = None,
    allow_when_disabled: bool = False,
    resolution_scale_override: Optional[float] = None,
    render_step_override: Optional[int] = None,
    shot_id: Optional[str] = None,
) -> Tuple[Path, Dict[str, Any]]:
    """Execute a validated RenderJobSpec inside an isolated Blender subprocess.

    Returns `(frames_dir, manifest_dict)`. Respects `BLENDER3D_ENABLED=false` unless
    the caller explicitly passes `allow_when_disabled=True` (e.g., private demo CLI).
    """
    if not allow_when_disabled and not is_blender3d_enabled():
        raise PermissionError(
            "Blender 3D module is disabled by default (BLENDER3D_ENABLED=false). "
            "Set BLENDER3D_ENABLED=true or pass allow_when_disabled=True for isolated CLI demos."
        )

    spec = validate_job_spec(raw_spec)
    work_dir = Path(work_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)

    # Pre-flight free disk safety check
    free_mb = shutil.disk_usage(work_dir).free / (1024.0 * 1024.0)
    if free_mb < min_free_disk_mb:
        raise RuntimeError(f"Insufficient free disk space: {free_mb:.1f} MB < {min_free_disk_mb:.1f} MB")

    binary = detect_blender_binary(blender_bin)
    b_ver = get_blender_version(binary)

    cache = RenderCache(cache_dir) if cache_dir else None
    use_cache = (
        cache is not None
        and resolution_scale_override is None
        and render_step_override is None
        and not shot_id
    )
    if use_cache:
        cached_dir = cache.lookup(spec, b_ver)
        if cached_dir is not None:
            manifest = json.loads((cached_dir / "manifest.json").read_text(encoding="utf-8"))
            manifest["cache_hit"] = True
            return cached_dir, manifest

    spec_path = work_dir / "spec.json"
    frames_dir = work_dir / "frames"
    manifest_path = frames_dir / "manifest.json"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)

    payload = spec.model_dump(mode="json")
    if resolution_scale_override is not None:
        payload["resolution_scale_override"] = max(0.25, min(1.0, float(resolution_scale_override)))
    if render_step_override is not None:
        payload["render_step"] = max(1, min(4, int(render_step_override)))
    spec_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    use_xvfb = spec.engine in ("BLENDER_EEVEE", "BLENDER_WORKBENCH") and not os.environ.get("DISPLAY")
    cmd = build_blender_cmd(binary, spec_path, frames_dir, manifest_path, use_xvfb=use_xvfb, shot_id=shot_id)
    env = sanitize_subprocess_env()
    log_path = work_dir / "blender.log"

    t0 = time.monotonic()
    with log_path.open("w", encoding="utf-8") as log_fh:
        proc = subprocess.Popen(
            cmd,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
            cwd=str(work_dir),
            start_new_session=True,
        )
        max_bytes = int(max_disk_mb * 1024 * 1024)
        deadline = t0 + timeout_sec
        while True:
            rc = proc.poll()
            if rc is not None:
                break
            now = time.monotonic()
            if now > deadline:
                _kill_process_group(proc)
                raise TimeoutError(
                    f"Blender render exceeded timeout ({timeout_sec:.1f}s); process group terminated."
                )
            if _dir_size_bytes(frames_dir) > max_bytes:
                _kill_process_group(proc)
                raise RuntimeError(
                    f"Blender render exceeded disk bound ({max_disk_mb:.1f} MB); process group terminated."
                )
            time.sleep(0.25)

    if rc != 0:
        tail = ""
        try:
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-1600:]
        except OSError:
            pass
        raise RuntimeError(f"Blender subprocess exited with code {rc}.\nTail:\n{tail}")

    if shot_id:
        expected_frames = next(
            (max(1, int(round(s.duration_sec * spec.fps))) for s in spec.shots if s.shot_id == shot_id),
            0,
        )
    else:
        expected_frames = spec.total_frames
    manifest = verify_render_output(frames_dir, manifest_path, expected_frames)
    manifest["cache_hit"] = False
    manifest["wall_elapsed_sec"] = round(time.monotonic() - t0, 3)
    manifest["disk_bytes"] = _dir_size_bytes(frames_dir)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    if use_cache:
        ok, _ = validate_cached_entry(frames_dir, spec.total_frames)
        if ok:
            cache.store(spec, b_ver, frames_dir)

    return frames_dir, manifest


def benchmark_environment(out_dir: Path, blender_bin: Optional[str] = None) -> Dict[str, Any]:
    """Quick CPU-only runner benchmark probing Blender version, cores, RAM, and Cycles speed."""
    binary = detect_blender_binary(blender_bin)
    b_ver = get_blender_version(binary)
    spec = {
        "schema_version": "1.0.0",
        "job_id": "bench_cycles_probe",
        "title": "CPU Benchmark Probe",
        "language": "en",
        "aspect": "9:16",
        "width": 540,
        "height": 960,
        "fps": 12,
        "preset": "preview",
        "engine": "CYCLES",
        "samples_override": 8,
        "shots": [
            {
                "shot_id": "bench_shot",
                "scene_family": "mechanical_motion",
                "duration_sec": 0.5,
                "assets": ["studio_backdrop", "freewheel_pawl_assembly"],
                "params": {"mode": "macro_coast", "pawl_count": 4, "ratchet_teeth": 24},
            }
        ],
    }
    frames_dir, manifest = run_blender_job(
        spec,
        work_dir=out_dir,
        timeout_sec=120.0,
        blender_bin=binary,
        allow_when_disabled=True,
        resolution_scale_override=1.0,
    )
    return {
        "blender_version": b_ver,
        "cpu_cores": os.cpu_count() or 1,
        "frames_rendered": manifest["total_frames"],
        "elapsed_sec": manifest["elapsed_sec"],
        "avg_sec_per_frame_540x960_8spp": manifest["avg_sec_per_frame"],
        "frames_dir": str(frames_dir),
    }
