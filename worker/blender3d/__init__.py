"""Isolated, CPU-safe procedural Blender 3D rendering module (Phase 1).

No `bpy` import happens at package import time so this package can be imported,
validated, cached, and tested inside standard Python environments without Blender.
Existing Shorts, Remotion long-form, and WordPress pipelines are completely untouched.
"""

from __future__ import annotations

import os

BLENDER3D_VERSION = "1.0.0"
ENV_ENABLED_FLAG = "BLENDER3D_ENABLED"


def is_blender3d_enabled() -> bool:
    """Return True only when BLENDER3D_ENABLED is explicitly set to a truthy value.

    Default is strictly False for Phase 1 safety and backward compatibility.
    """
    return os.getenv(ENV_ENABLED_FLAG, "false").strip().lower() in {"1", "true", "yes", "on"}


__all__ = [
    "BLENDER3D_VERSION",
    "ENV_ENABLED_FLAG",
    "is_blender3d_enabled",
]
