"""Patch lineage utilities (registry/health).

Kept small for the locked organism build.
"""

from .patch_registry import (
    PatchMeta,
    PatchRegistry,
    get_patch_registry,
    get_patches_dir,
    compute_patch_line_signature,
    compute_patch_health,
    load_registry,
    save_registry,
    record_patch_run,
    get_patch_status,
    list_patch_status,
)

__all__ = [
    "PatchMeta",
    "PatchRegistry",
    "get_patch_registry",
    "get_patches_dir",
    "compute_patch_line_signature",
    "compute_patch_health",
    "load_registry",
    "save_registry",
    "record_patch_run",
    "get_patch_status",
    "list_patch_status",
]
