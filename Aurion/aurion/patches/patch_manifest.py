from aurion_core.repo_guard import assert_path_not_in_repo
import json
import logging
from enum import Enum
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

class PatchProfile(str, Enum):
    """Patch profile types for organizing patch lines"""
    CANONICAL = "canonical"
    FULL_HISTORY = "full_history"
    SELFTEST = "selftest"
    INTERNAL = "internal"


def _load_config():
    from aurion.config import PATCH_MANIFEST_PATH
    return PATCH_MANIFEST_PATH

def load_patch_manifest() -> Dict[str, Any]:
    try:
        manifest_path = _load_config()
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        if not manifest_path.exists():
            return {"status": "ok", "manifest": {"version": "0.1.0", "patches": []}}
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)
        return {"status": "ok", "manifest": manifest}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        logger.warning("[OPS_WARN] patch_manifest", exc_info=True)
        return {"status": "error", "reason": str(e)}

def save_patch_manifest(manifest: Dict[str, Any]) -> Dict[str, Any]:
    try:
        manifest_path = _load_config()
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        assert_path_not_in_repo(manifest_path)
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False, sort_keys=True)
        return {"status": "ok"}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        logger.warning("[OPS_WARN] patch_manifest", exc_info=True)
        return {"status": "error", "reason": str(e)}

def validate_manifest(manifest: Dict[str, Any]) -> Dict[str, Any]:
    try:
        patches = manifest.get("patches", [])
        patch_ids = set()
        for patch in patches:
            patch_id = patch.get("id")
            if not patch_id:
                return {"status": "error", "reason": "missing_patch_id"}
            if patch_id in patch_ids:
                return {"status": "error", "reason": f"duplicate_patch_id_{patch_id}"}
            patch_ids.add(patch_id)
            depends_on = patch.get("depends_on", [])
            for dep in depends_on:
                if dep not in patch_ids:
                    return {"status": "error", "reason": f"missing_dependency_{dep}"}                                                                           
        return {"status": "ok"}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        logger.warning("[OPS_WARN] patch_manifest", exc_info=True)
        return {"status": "error", "reason": str(e)}


def build_patch_manifest(registry: Optional[Any] = None) -> dict:
    """
    Build patch manifest organized by profiles.
    
    Args:
        registry: Optional PatchRegistry instance. If None, creates one.
    
    Returns:
        dict: {
            "status": "ok" | "warn" | "error",
            "summary": str,
            "details": {
                "profiles": {
                    "canonical": [patch_name1, patch_name2, ...],
                    "full_history": [...],
                    "selftest": [...],
                    "internal": [...],
                }
            },
            "metrics": {
                "total": int,
                "canonical": int,
                "full_history": int,
                "selftest": int,
                "internal": int,
            },
            "errors": [...]
        }
    """
    errors = []
    details = {
        "profiles": {
            "canonical": [],
            "full_history": [],
            "selftest": [],
            "internal": []
        }
    }
    metrics = {
        "total": 0,
        "canonical": 0,
        "full_history": 0,
        "selftest": 0,
        "internal": 0
    }
    
    try:
        if registry is None:
            from aurion.patches.patch_registry import get_patch_registry
            registry = get_patch_registry()
        
        patches = registry.list_all_patches_with_status()
        metrics["total"] = len(patches)
        
        canonical_patches = []
        full_history_patches = []
        selftest_patches = []
        internal_patches = []
        
        for meta in patches:
            patch_name = meta.name
            
            full_history_patches.append(patch_name)
            
            if meta.is_internal:
                internal_patches.append(patch_name)
            
            if meta.is_selftest:
                selftest_patches.append(patch_name)
            
            if meta.is_candidate_for_canonical:
                if not (meta.is_internal or meta.is_selftest):
                    if meta.is_base or not meta.is_autofix:
                        canonical_patches.append(patch_name)
        
        canonical_patches.sort()
        full_history_patches.sort()
        selftest_patches.sort()
        internal_patches.sort()
        
        details["profiles"]["canonical"] = canonical_patches
        details["profiles"]["full_history"] = full_history_patches
        details["profiles"]["selftest"] = selftest_patches
        details["profiles"]["internal"] = internal_patches
        
        metrics["canonical"] = len(canonical_patches)
        metrics["full_history"] = len(full_history_patches)
        metrics["selftest"] = len(selftest_patches)
        metrics["internal"] = len(internal_patches)
        
        summary = f"Built manifest: {metrics['total']} total, {metrics['canonical']} canonical, {metrics['full_history']} full_history"
        status = "ok" if not errors else "warn"
        
        return {
            "status": status,
            "summary": summary,
            "details": details,
            "metrics": metrics,
            "errors": errors
        }
    
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        error_msg = f"Failed to build patch manifest: {str(e)}"
        logger.error(error_msg, exc_info=True)
        errors.append(error_msg)
        return {
            "status": "error",
            "summary": error_msg,
            "details": details,
            "metrics": metrics,
            "errors": errors
        }


def get_profile_patch_list(profile: PatchProfile, registry: Optional[Any] = None) -> List[str]:
    """
    Get sorted list of patch names for a given profile.
    
    Args:
        profile: PatchProfile enum value
        registry: Optional PatchRegistry instance. If None, creates one.
    
    Returns:
        List[str]: Sorted list of patch names
    """
    try:
        manifest_result = build_patch_manifest(registry)
        if manifest_result["status"] != "ok":
            logger.warning(f"Failed to build manifest: {manifest_result.get('summary', 'unknown error')}")
            return []
        
        profiles = manifest_result["details"]["profiles"]
        profile_key = profile.value if isinstance(profile, PatchProfile) else str(profile)
        return profiles.get(profile_key, [])
    
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        logger.error(f"Failed to get profile patch list: {str(e)}", exc_info=True)
        return []

