from aurion_core.repo_guard import assert_path_not_in_repo
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List

logger = logging.getLogger(__name__)

def _load_config():
    from aurion.config import PATCH_REGISTRY_PATH
    return PATCH_REGISTRY_PATH

def load_registry() -> Dict[str, Any]:
    try:
        registry_path = _load_config()
        registry_path.parent.mkdir(parents=True, exist_ok=True)
        assert_path_not_in_repo(registry_path)
        # If missing, create a deterministic empty registry file so that users
        # can inspect the state immediately after installation.
        if not registry_path.exists():
            registry = {"version": "0.1.0", "entries": []}
            with open(registry_path, "w", encoding="utf-8") as f:
                json.dump(registry, f, indent=2, ensure_ascii=False, sort_keys=True)
            return {"status": "ok", "registry": registry}
        with open(registry_path, encoding="utf-8") as f:
            registry = json.load(f)
        return {"status": "ok", "registry": registry}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        logger.warning("[OPS_WARN] patch_registry", exc_info=True)
        return {"status": "error", "reason": str(e)}

def save_registry(registry: Dict[str, Any]) -> Dict[str, Any]:
    try:
        registry_path = _load_config()
        registry_path.parent.mkdir(parents=True, exist_ok=True)
        assert_path_not_in_repo(registry_path)
        with open(registry_path, "w", encoding="utf-8") as f:
            json.dump(registry, f, indent=2, ensure_ascii=False, sort_keys=True)
        return {"status": "ok"}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        logger.warning("[OPS_WARN] patch_registry", exc_info=True)
        return {"status": "error", "reason": str(e)}

def record_patch_run(patch_id: str, status: str, sha256: str, runtime: float, notes: Optional[list] = None) -> Dict[str, Any]:
    try:
        reg_res = load_registry()
        if reg_res["status"] != "ok":
            return reg_res
        registry = reg_res["registry"]
        entry = {
            "id": patch_id,
            # Ops-only metadata (excluded from proofs / truth scope).
            "ops_only": True,
            "proof_excluded": True,
            "applied_at": datetime.utcnow().isoformat() + "Z",
            "status": status,
            "sha256": sha256,
            "runtime": runtime,
            "notes": notes or []
        }
        registry.setdefault("entries", []).append(entry)
        return save_registry(registry)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        logger.warning("[OPS_WARN] patch_registry", exc_info=True)
        return {"status": "error", "reason": str(e)}

def get_patch_status(patch_id: str) -> Dict[str, Any]:
    """
    Get patch status by patch ID or name.
    
    Args:
        patch_id: Patch ID (string) or patch name
    
    Returns:
        Dict with status and entry information
    """
    try:
        reg_res = load_registry()
        if reg_res["status"] != "ok":
            return reg_res
        registry = reg_res["registry"]
        
        for entry in registry.get("entries", []):
            entry_id = entry.get("id", "")
            if str(entry_id) == str(patch_id) or entry_id == patch_id:
                return {"status": "ok", "entry": entry}
        
        return {"status": "error", "reason": "patch_not_found"}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        logger.warning("[OPS_WARN] patch_registry", exc_info=True)
        return {"status": "error", "reason": str(e)}

def list_patch_status() -> Dict[str, Any]:
    """
    List all patch status entries from JSON registry.
    
    Returns:
        Dict with status and list of entries
    """
    try:
        reg_res = load_registry()
        if reg_res["status"] != "ok":
            return reg_res
        return {"status": "ok", "entries": reg_res["registry"].get("entries", [])}                                                                              
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        logger.warning("[OPS_WARN] patch_registry", exc_info=True)
        return {"status": "error", "reason": str(e), "entries": []}


@dataclass
class PatchMeta:
    """Metadata for a patch file"""
    id: int
    name: str
    filename: str
    filepath: Path
    category: str = "unknown"
    is_placeholder: bool = False
    is_legacy: bool = False
    is_stable: bool = False
    is_internal: bool = False
    is_selftest: bool = False
    is_autofix: bool = False
    is_base: bool = False
    is_shadow: bool = False
    is_candidate_for_canonical: bool = False
    tags: List[str] = field(default_factory=list)
    profile_tags: List[str] = field(default_factory=list)
    last_status: str = "unknown"
    last_run_at: Optional[str] = None
    last_error: Optional[str] = None
    run_count: int = 0
    
    @classmethod
    def from_filepath(cls, filepath: Path) -> Optional['PatchMeta']:
        """
        Create PatchMeta from a patch file path.
        
        Args:
            filepath: Path to patch file
        
        Returns:
            PatchMeta instance or None if filepath is invalid
        """
        try:
            if not filepath.exists() or not filepath.is_file():
                return None
            
            filename = filepath.name
            if not filename.endswith('.py'):
                return None
            
            name = filename[:-3]
            
            id_match = re.search(r'patch_DB_(\d+)', filename)
            if not id_match:
                id_match = re.search(r'patch_(\d+)', filename)
            if not id_match:
                id_match = re.search(r'(\d{4,})', filename)
            
            patch_id = int(id_match.group(1)) if id_match else 0
            
            filepath_str = str(filepath)
            filename_lower = filename.lower()
            category = "unknown"
            is_placeholder = False
            is_legacy = False
            is_stable = False
            is_internal = False
            is_selftest = False
            is_autofix = False
            is_base = False
            is_shadow = False
            is_candidate_for_canonical = False
            tags = []
            profile_tags = []
            
            if "placeholder" in filepath_str.lower() or "placeholder" in filename_lower:
                category = "placeholder"
                is_placeholder = True
                tags.append("placeholder")
            elif "legacy" in filepath_str.lower() or "legacy" in filename_lower:
                category = "legacy"
                is_legacy = True
                tags.append("legacy")
            elif "stable" in filepath_str.lower() or "stable" in filename_lower:
                category = "stable"
                is_stable = True
                tags.append("stable")
            elif "experimental" in filepath_str.lower() or "experimental" in filename_lower:
                category = "experimental"
                tags.append("experimental")
            elif "autofix" in filename_lower:
                category = "autofix"
                is_autofix = True
                tags.append("autofix")
            
            if "selftest" in filename_lower:
                is_selftest = True
                tags.append("selftest")
                profile_tags.append("selftest")
            
            if "base_" in filename_lower or filename_lower.startswith("base"):
                is_base = True
                tags.append("base")
                category = "base" if category == "unknown" else category
            
            if "shadow" in filename_lower:
                is_shadow = True
                tags.append("shadow")
            
            internal_patterns = [
                "patch_logger", "patch_runner", "patch_sanitizer", "patch_template",
                "runner", "logger", "sanitizer", "template"
            ]
            if any(pattern in filename_lower for pattern in internal_patterns):
                is_internal = True
                tags.append("internal")
                profile_tags.append("internal")
            
            if "tools" in filepath_str.lower() or "internal" in filepath_str.lower():
                if any(part in filepath_str.lower() for part in ["/tools/", "\\tools\\", "/internal/", "\\internal\\"]):
                    is_internal = True
                    tags.append("internal")
                    profile_tags.append("internal")
            
            if is_base:
                is_candidate_for_canonical = True
                profile_tags.append("canonical")
            elif not (is_internal or is_selftest or is_shadow):
                is_candidate_for_canonical = True
                if is_autofix:
                    profile_tags.append("autofix")
                else:
                    profile_tags.append("canonical")
            
            if "guard" in filename_lower:
                tags.append("guard")
            if "import_fix" in filename_lower:
                tags.append("import_fix")
            
            if is_stable:
                profile_tags.append("full_history")
            
            return cls(
                id=patch_id,
                name=name,
                filename=filename,
                filepath=filepath,
                category=category,
                is_placeholder=is_placeholder,
                is_legacy=is_legacy,
                is_stable=is_stable,
                is_internal=is_internal,
                is_selftest=is_selftest,
                is_autofix=is_autofix,
                is_base=is_base,
                is_shadow=is_shadow,
                is_candidate_for_canonical=is_candidate_for_canonical,
                tags=tags,
                profile_tags=profile_tags
            )
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            logger.warning(f"Failed to create PatchMeta from {filepath}: {e}")
            return None


class PatchRegistry:
    """Registry for managing patch metadata"""
    
    def __init__(self, project_root: Optional[Path] = None):
        """
        Initialize PatchRegistry.
        
        Args:
            project_root: Optional project root path. If None, auto-detect from current file.
        """
        if project_root is None:
            current_file = Path(__file__).resolve()
            for parent in [current_file.parents[1], current_file.parents[2], current_file.parents[3]]:
                if (parent / 'aurion' / '__init__.py').exists() or (parent / 'aurion').is_dir():
                    project_root = parent
                    break
            if project_root is None:
                project_root = current_file.parents[2]
        
        self._project_root = project_root
        self._patches_dir = None
        self._patches_cache: Optional[List[PatchMeta]] = None
    
    @property
    def patches_dir(self) -> Path:
        """Get patches directory path"""
        if self._patches_dir is None:
            patches_candidates = [
                self._project_root / "patches",
                self._project_root / "aurion" / "patches",
                self._project_root / "aurion" / "patches" / "patches"
            ]
            for candidate in patches_candidates:
                if candidate.exists() and candidate.is_dir():
                    self._patches_dir = candidate
                    break
            if self._patches_dir is None:
                self._patches_dir = self._project_root / "patches"
                self._patches_dir.mkdir(parents=True, exist_ok=True)
        return self._patches_dir
    
    def list_all_patches(self) -> List[PatchMeta]:
        """
        List all patches in the patches directory.
        
        Returns:
            List of PatchMeta instances
        """
        if self._patches_cache is not None:
            return self._patches_cache
        
        patches = []
        patches_dir = self.patches_dir
        
        if not patches_dir.exists():
            logger.warning(f"Patches directory does not exist: {patches_dir}")
            return []
        
        try:
            for filepath in patches_dir.rglob("*.py"):
                if filepath.name.startswith("patch_"):
                    patch_meta = PatchMeta.from_filepath(filepath)
                    if patch_meta:
                        patches.append(patch_meta)
            
            patches.sort(key=lambda p: p.id)
            self._patches_cache = patches
            logger.info(f"Found {len(patches)} patches in {patches_dir}")
            return patches
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            logger.error(f"Failed to list patches: {e}", exc_info=True)
            return []
    
    def get_patch_by_name(self, name: str) -> Optional[PatchMeta]:
        """
        Get patch by name (filename without extension).
        
        Args:
            name: Patch name (e.g., "patch_DB_1401_autofix")
        
        Returns:
            PatchMeta instance or None if not found
        """
        patches = self.list_all_patches()
        for patch in patches:
            if patch.name == name or patch.filename == name or patch.filename == f"{name}.py":
                return patch
        return None
    
    def get_patch_by_id(self, patch_id: int) -> Optional[PatchMeta]:
        """
        Get patch by ID.
        
        Args:
            patch_id: Patch ID (e.g., 1401)
        
        Returns:
            PatchMeta instance or None if not found
        """
        patches = self.list_all_patches()
        for patch in patches:
            if patch.id == patch_id:
                return patch
        return None
    
    def invalidate_cache(self):
        """Invalidate the patches cache to force re-scan"""
        self._patches_cache = None
    
    @property
    def total_patches(self) -> int:
        """Get total number of patches"""
        return len(self.list_all_patches())
    
    def load_status_index(self) -> Dict[str, dict]:
        """
        Load JSON registry and return status index by patch name.
        
        Returns:
            Dict mapping patch_name to status info:
            {
                "patch_name": {
                    "status": str,
                    "last_run_at": str,
                    "last_error": str,
                    "run_count": int
                },
                ...
            }
        """
        try:
            status_result = list_patch_status()
            if status_result.get("status") != "ok":
                logger.warning(f"Failed to load patch status: {status_result.get('reason', 'unknown')}")
                return {}
            
            entries = status_result.get("entries", [])
            status_index = {}
            
            for entry in entries:
                patch_id = entry.get("id", "")
                status = entry.get("status", "unknown")
                applied_at = entry.get("applied_at", "")
                notes = entry.get("notes", [])
                
                patch_name = str(patch_id)
                
                if patch_name not in status_index:
                    status_index[patch_name] = {
                        "status": status,
                        "last_run_at": applied_at,
                        "last_error": None,
                        "run_count": 0
                    }
                
                status_index[patch_name]["run_count"] += 1
                
                if applied_at and (not status_index[patch_name]["last_run_at"] or applied_at > status_index[patch_name]["last_run_at"]):
                    status_index[patch_name]["last_run_at"] = applied_at
                    status_index[patch_name]["status"] = status
                
                if status == "failed" and notes:
                    error_msg = " ".join(str(n) for n in notes if n)
                    if error_msg:
                        status_index[patch_name]["last_error"] = error_msg
            
            logger.debug(f"Loaded status index for {len(status_index)} patches")
            return status_index
        
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            logger.error(f"Failed to load status index: {e}", exc_info=True)
            return {}
    
    def attach_status_to_meta(self, metas: List[PatchMeta]) -> List[PatchMeta]:
        """
        Attach runtime status information from JSON registry to PatchMeta instances.
        
        Args:
            metas: List of PatchMeta instances
        
        Returns:
            List of PatchMeta instances with status information attached
        """
        try:
            status_index = self.load_status_index()
            
            for meta in metas:
                status_info = status_index.get(meta.name) or status_index.get(meta.filename) or status_index.get(str(meta.id))
                
                if status_info:
                    meta.last_status = status_info.get("status", "unknown")
                    meta.last_run_at = status_info.get("last_run_at")
                    meta.last_error = status_info.get("last_error")
                    meta.run_count = status_info.get("run_count", 0)
            
            logger.debug(f"Attached status to {len(metas)} patch metas")
            return metas
        
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            logger.error(f"Failed to attach status to meta: {e}", exc_info=True)
            return metas
    
    def list_all_patches_with_status(self) -> List[PatchMeta]:
        """
        List all patches with runtime status information from JSON registry.
        
        Returns:
            List of PatchMeta instances with status information attached
        """
        patches = self.list_all_patches()
        return self.attach_status_to_meta(patches)


def get_patches_dir(project_root: Optional[Path] = None) -> Path:
    """
    Get patches directory path.
    
    Args:
        project_root: Optional project root path. If None, auto-detect.
    
    Returns:
        Path to patches directory
    """
    registry = PatchRegistry(project_root)
    return registry.patches_dir


def get_patch_registry(project_root: Optional[Path] = None) -> PatchRegistry:   
    """
    Get PatchRegistry instance.

    Args:
        project_root: Optional project root path. If None, auto-detect.

    Returns:
        PatchRegistry instance
    """
    return PatchRegistry(project_root)


def compute_patch_line_signature(metas: Optional[List[PatchMeta]] = None) -> str:
    """
    Compute hash signature based on sorted list of patch names and IDs.
    
    Args:
        metas: Optional list of PatchMeta instances. If None, loads via PatchRegistry.
    
    Returns:
        SHA256 hash string (hexdigest) of sorted patch line
    """
    try:
        if metas is None:
            registry = PatchRegistry()
            metas = registry.list_all_patches()
        
        if not metas:
            logger.warning("No patches found for signature computation")
            return hashlib.sha256(b"").hexdigest()
        
        patch_line = "|".join(sorted([f"{meta.name}:{meta.id}" for meta in metas]))
        signature = hashlib.sha256(patch_line.encode('utf-8')).hexdigest()
        
        logger.info(f"Computed patch line signature: {signature[:16]}... ({len(metas)} patches)")
        return signature
    
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        logger.error(f"Failed to compute patch line signature: {e}", exc_info=True)
        return hashlib.sha256(b"error").hexdigest()


def compute_patch_health(metas: Optional[List[PatchMeta]] = None) -> dict:
    """
    Compute patch health score and statistics.
    
    Args:
        metas: Optional list of PatchMeta instances. If None, loads via PatchRegistry with status.
    
    Returns:
        dict: {
            "status": "ok" | "warn" | "error",
            "summary": str,
            "details": {
                "total": int,
                "by_status": {...},
                "by_category": {...},
                "failed_patches": [...],
                "dangerous_suspects": [...]
            },
            "metrics": {
                "health_score": float
            },
            "errors": [...]
        }
    """
    errors = []

    # Ensure the JSON registry file exists for inspection even if the caller
    # only requests computed health (no runs recorded yet).
    _ = load_registry()
    
    try:
        if metas is None:
            registry = PatchRegistry()
            metas = registry.list_all_patches_with_status()
        
        if not metas:
            return {
                "status": "warn",
                "summary": "No patches found",
                "details": {
                    "total": 0,
                    "by_status": {},
                    "by_category": {},
                    "failed_patches": [],
                    "dangerous_suspects": []
                },
                "metrics": {
                    "health_score": 0.0
                },
                "errors": []
            }
        
        total = len(metas)
        by_status = {}
        by_category = {}
        failed_patches = []
        dangerous_suspects = []
        
        for meta in metas:
            status = meta.last_status.lower() if meta.last_status else "unknown"
            by_status[status] = by_status.get(status, 0) + 1
            
            category = meta.category.lower() if meta.category else "unknown"
            by_category[category] = by_category.get(category, 0) + 1
            
            if meta.is_base:
                by_category["base"] = by_category.get("base", 0) + 1
            if meta.is_autofix:
                by_category["autofix"] = by_category.get("autofix", 0) + 1
            if meta.is_selftest:
                by_category["selftest"] = by_category.get("selftest", 0) + 1
            if meta.is_internal:
                by_category["internal"] = by_category.get("internal", 0) + 1
            if meta.is_shadow:
                by_category["shadow"] = by_category.get("shadow", 0) + 1
            if not (meta.is_base or meta.is_autofix or meta.is_selftest or meta.is_internal or meta.is_shadow):
                by_category["other"] = by_category.get("other", 0) + 1
            
            if status == "failed":
                failed_patches.append(meta.name)
            
            if meta.last_error:
                error_lower = meta.last_error.lower()
                dangerous_patterns = [
                    "drop table", "delete from", "truncate", "alter table",
                    "drop database", "drop schema", "rm -rf", "shutil.rmtree",
                    "os.remove", "unlink", "delete", "remove"
                ]
                if any(pattern in error_lower for pattern in dangerous_patterns):
                    dangerous_suspects.append(meta.name)
            
            try:
                if meta.filepath.exists():
                    content = meta.filepath.read_text(encoding='utf-8').lower()
                    for pattern in dangerous_patterns:
                        if pattern in content:
                            dangerous_suspects.append(meta.name)
                            break
            except (OSError, UnicodeDecodeError) as e:
                # Best-effort: we do not silently swallow. If we can't read, we skip content scan.
                print(f"WARN: patch health scan could not read {meta.filepath}: {e}")
        
        failed_count = by_status.get("failed", 0)
        legacy_count = by_category.get("legacy", 0)
        placeholder_count = by_category.get("placeholder", 0)
        
        failed_ratio = failed_count / total if total > 0 else 0.0
        legacy_ratio = legacy_count / total if total > 0 else 0.0
        placeholder_ratio = placeholder_count / total if total > 0 else 0.0
        
        health_score = max(0.0, min(1.0, 1.0 - (failed_ratio * 0.1 + legacy_ratio * 0.05 + placeholder_ratio * 0.05)))
        
        if failed_count > 0 or len(dangerous_suspects) > 0:
            status_result = "error"
            summary = f"Patch health: {health_score:.2f} ({failed_count} failed, {len(dangerous_suspects)} dangerous)"
        elif legacy_ratio > 0.3 or placeholder_ratio > 0.2:
            status_result = "warn"
            summary = f"Patch health: {health_score:.2f} (high legacy/placeholder ratio)"
        else:
            status_result = "ok"
            summary = f"Patch health: {health_score:.2f} ({total} patches)"
        
        logger.info(f"Computed patch health: {summary}")
        
        return {
            "status": status_result,
            "summary": summary,
            "details": {
                "total": total,
                "by_status": by_status,
                "by_category": by_category,
                "failed_patches": sorted(set(failed_patches)),
                "dangerous_suspects": sorted(set(dangerous_suspects))
            },
            "metrics": {
                "health_score": round(health_score, 3),
                "failed_ratio": round(failed_ratio, 3),
                "legacy_ratio": round(legacy_ratio, 3),
                "placeholder_ratio": round(placeholder_ratio, 3)
            },
            "errors": errors
        }
    
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        logger.error(f"Failed to compute patch health: {e}", exc_info=True)
        return {
            "status": "error",
            "summary": f"Failed to compute patch health: {str(e)}",
            "details": {
                "total": 0,
                "by_status": {},
                "by_category": {},
                "failed_patches": [],
                "dangerous_suspects": []
            },
            "metrics": {
                "health_score": 0.0
            },
            "errors": [str(e)]
        }


def quick_patch_audit() -> dict:
    """
    Quick patch audit for OMEGA / Operator dashboard.
    
    Combines patch line signature, health score, and basic statistics.
        
    Returns:
        dict: {
            "status": "ok" | "warn" | "error",
            "summary": str,
            "details": {
                "signature": str,
                "health": {...},
                "statistics": {...}
            },
            "metrics": {...},
            "errors": [...]
        }
    """
    try:
        logger.info("[QUICK_AUDIT] Starting patch audit...")
        
        registry = PatchRegistry()
        metas = registry.list_all_patches_with_status()
        
        signature = compute_patch_line_signature(metas)
        health = compute_patch_health(metas)
        
        statistics = {
            "total_patches": len(metas),
            "patches_with_status": len([m for m in metas if m.last_status != "unknown"]),
            "patches_with_errors": len([m for m in metas if m.last_error]),
            "average_run_count": round(sum(m.run_count for m in metas) / len(metas), 2) if metas else 0.0,
            "categories": len(set(m.category for m in metas if m.category != "unknown"))
        }
        
        overall_status = health.get("status", "ok")
        if overall_status == "error":
            summary = f"Patch audit: {health.get('summary', 'error')}"
        elif overall_status == "warn":
            summary = f"Patch audit: {health.get('summary', 'warning')}"
        else:
            summary = f"Patch audit: {len(metas)} patches, health {health.get('metrics', {}).get('health_score', 0.0):.2f}"
        
        logger.info(f"[QUICK_AUDIT] Completed: {summary}")
        
        return {
            "status": overall_status,
            "summary": summary,
            "details": {
                "signature": signature,
                "health": health,
                "statistics": statistics
            },
            "metrics": {
                **health.get("metrics", {}),
                "signature_length": len(signature)
            },
            "errors": health.get("errors", [])
        }
    
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        logger.error(f"[QUICK_AUDIT] Fatal error: {e}", exc_info=True)
        return {
            "status": "error",
            "summary": f"Fatal error during audit: {str(e)}",
            "details": {
                "signature": "",
                "health": {},
                "statistics": {}
            },
            "metrics": {},
            "errors": [str(e)]
        }


# USAGE EXAMPLE:
#
# from aurion.patches.patch_registry import PatchMeta, PatchRegistry, get_patches_dir, get_patch_registry
#
# # Get registry instance
# registry = get_patch_registry()
#
# # List all patches
# all_patches = registry.list_all_patches()
# print(f"Found {len(all_patches)} patches")
#
# # Get patch by ID
# patch = registry.get_patch_by_id(1401)
# if patch:
#     print(f"Patch {patch.id}: {patch.filename}, category: {patch.category}")
#
# # Get patch by name
# patch = registry.get_patch_by_name("patch_DB_1401_autofix")
# if patch:
#     print(f"Patch path: {patch.filepath}")
#
# # Access patches directory
# patches_dir = get_patches_dir()
# print(f"Patches directory: {patches_dir}")
#
# # Create PatchMeta from filepath
# patch_file = patches_dir / "patch_DB_1401_autofix.py"
# patch_meta = PatchMeta.from_filepath(patch_file)
# if patch_meta:
#     print(f"Patch ID: {patch_meta.id}, Tags: {patch_meta.tags}")
