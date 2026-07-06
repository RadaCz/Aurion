"""Expedition Content Loader - SSOT loader for expedition content files.

Loads expedition content from:
- game/content/expeditions/*.json (individual expedition templates)
- game/content/expeditions/index.json (expedition index)
- game/content/expeditions/*.jsonl (optional JSONL format for bulk content)

Provides indexed access to expedition templates, NPC encounters, and key drop tables.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


def load_expedition_index(repo_root: Optional[Path] = None) -> Dict[str, Any]:
    """Load expedition index from game/content/expeditions/index.json.
    
    Returns:
        {
            "schema": "expedition_index_v1",
            "items": [
                {"key": "ruins_01", "title": "...", "difficulty": 1, "tags": [...]},
                "more_entries": "omitted"
            ]
        }
    """
    if repo_root is None:
        # Default: assume we're in game/mvp/expedition_content_loader.py -> game/ -> repo root
        repo_root = Path(__file__).resolve().parents[2]
    
    index_path = repo_root / "game" / "content" / "expeditions" / "index.json"
    
    if not index_path.exists():
        return {"schema": "expedition_index_v1", "items": []}
    
    try:
        content = index_path.read_text(encoding="utf-8")
        data = json.loads(content)
        if not isinstance(data, dict):
            return {"schema": "expedition_index_v1", "items": []}
        return data
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return {"schema": "expedition_index_v1", "items": []}


def load_expedition_template(expedition_key: str, repo_root: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """Load a single expedition template by key.
    
    Args:
        expedition_key: e.g., "ruins_01", "woods_02"
        repo_root: Optional repo root path
    
    Returns:
        Expedition template dict or None if not found
    """
    if repo_root is None:
        # Default: assume we're in game/mvp/expedition_content_loader.py -> game/ -> repo root
        repo_root = Path(__file__).resolve().parents[2]
    
    # Try JSON file first
    json_path = repo_root / "game" / "content" / "expeditions" / f"{expedition_key}.json"
    if json_path.exists():
        try:
            content = json_path.read_text(encoding="utf-8")
            data = json.loads(content)
            if isinstance(data, dict):
                # Validate schema (fail-closed)
                _validate_expedition_template(data, expedition_key)
                return data
        except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
            raise ValueError(f"Failed to load expedition template {expedition_key}: {e}") from e
    
    # Try JSONL format (if exists)
    jsonl_path = repo_root / "game" / "content" / "expeditions" / f"{expedition_key}.jsonl"
    if jsonl_path.exists():
        try:
            lines = jsonl_path.read_text(encoding="utf-8").splitlines()
            for line in lines:
                if not line.strip():
                    continue
                data = json.loads(line)
                if isinstance(data, dict) and data.get("key") == expedition_key:
                    # Validate schema (fail-closed)
                    _validate_expedition_template(data, expedition_key)
                    return data
        except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
            raise ValueError(f"Failed to load expedition template {expedition_key} from JSONL: {e}") from e
    
    return None


def _validate_expedition_template(template: Dict[str, Any], expedition_key: str) -> None:
    """Validate expedition template schema (fail-closed).
    
    Raises:
        ValueError: If template structure is invalid
    """
    if not isinstance(template, dict):
        raise ValueError(f"Expedition template {expedition_key} must be a dict")
    
    # Validate steps
    steps = template.get("steps")
    if not isinstance(steps, list):
        raise ValueError(f"Expedition template {expedition_key} must have 'steps' as a list")
    
    if len(steps) == 0:
        raise ValueError(f"Expedition template {expedition_key} must have at least one step")
    
    # Validate each step
    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ValueError(f"Expedition template {expedition_key} step {i} must be a dict")
        
        # Validate choices
        choices = step.get("choices")
        if not isinstance(choices, list):
            raise ValueError(f"Expedition template {expedition_key} step {i} must have 'choices' as a list")
        
        if len(choices) < 2:
            raise ValueError(f"Expedition template {expedition_key} step {i} must have at least 2 choices")
        
        # Validate each choice
        for j, choice in enumerate(choices):
            if not isinstance(choice, dict):
                raise ValueError(f"Expedition template {expedition_key} step {i} choice {j} must be a dict")
            
            # Choice must have id or label
            if "id" not in choice and "label" not in choice:
                raise ValueError(f"Expedition template {expedition_key} step {i} choice {j} must have 'id' or 'label'")


def load_all_expedition_templates(repo_root: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Load all expedition templates into an indexed dictionary.
    
    Returns:
        {
            "ruins_01": {"template": "example_template"},
            "ruins_02": {"template": "example_template"},
            "more_entries": "omitted"
        }
    """
    if repo_root is None:
        # Default: assume we're in game/mvp/expedition_content_loader.py -> game/ -> repo root
        repo_root = Path(__file__).resolve().parents[2]
    
    index = load_expedition_index(repo_root)
    items = index.get("items", [])
    if not isinstance(items, list):
        items = []
    
    templates: Dict[str, Dict[str, Any]] = {}
    
    for item in items:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key", ""))
        if not key:
            continue
        
        template = load_expedition_template(key, repo_root)
        if template:
            templates[key] = template
    
    return templates


def load_expeditions_core_jsonl(repo_root: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Load expeditions_core_v1.jsonl if it exists.
    
    Returns:
        List of expedition core definitions
    """
    if repo_root is None:
        # Default: assume we're in game/mvp/expedition_content_loader.py -> game/ -> repo root
        repo_root = Path(__file__).resolve().parents[2]
    
    jsonl_path = repo_root / "game" / "content" / "expeditions" / "expeditions_core_v1.jsonl"
    
    if not jsonl_path.exists():
        return []
    
    items: List[Dict[str, Any]] = []
    try:
        lines = jsonl_path.read_text(encoding="utf-8").splitlines()
        for line in lines:
            if not line.strip():
                continue
            data = json.loads(line)
            if isinstance(data, dict):
                items.append(data)
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("EXPEDITION_CONTENT_LOAD_FAILED") from e
    
    return items


def load_expeditions_npc_jsonl(repo_root: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Load expeditions_npc_v1.jsonl if it exists.
    
    Returns:
        List of NPC encounter definitions
    """
    if repo_root is None:
        # Default: assume we're in game/mvp/expedition_content_loader.py -> game/ -> repo root
        repo_root = Path(__file__).resolve().parents[2]
    
    jsonl_path = repo_root / "game" / "content" / "expeditions" / "expeditions_npc_v1.jsonl"
    
    if not jsonl_path.exists():
        return []
    
    items: List[Dict[str, Any]] = []
    try:
        lines = jsonl_path.read_text(encoding="utf-8").splitlines()
        for line in lines:
            if not line.strip():
                continue
            data = json.loads(line)
            if isinstance(data, dict):
                items.append(data)
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("EXPEDITION_CONTENT_LOAD_FAILED") from e
    
    return items


def load_expeditions_keys_jsonl(repo_root: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Load expeditions_keys_v1.jsonl if it exists.
    
    Returns:
        List of key drop table definitions
    """
    if repo_root is None:
        # Default: assume we're in game/mvp/expedition_content_loader.py -> game/ -> repo root
        repo_root = Path(__file__).resolve().parents[2]
    
    jsonl_path = repo_root / "game" / "content" / "expeditions" / "expeditions_keys_v1.jsonl"
    
    if not jsonl_path.exists():
        return []
    
    items: List[Dict[str, Any]] = []
    try:
        lines = jsonl_path.read_text(encoding="utf-8").splitlines()
        for line in lines:
            if not line.strip():
                continue
            data = json.loads(line)
            if isinstance(data, dict):
                items.append(data)
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("EXPEDITION_CONTENT_LOAD_FAILED") from e
    
    return items


class ExpeditionContentIndex:
    """SSOT index for all expedition content."""
    
    def __init__(self, repo_root: Optional[Path] = None):
        if repo_root is None:
            # Default: assume we're in game/mvp/expedition_content_loader.py -> game/ -> repo root
            repo_root = Path(__file__).resolve().parents[2]
        self.repo_root = repo_root
        self._templates: Optional[Dict[str, Dict[str, Any]]] = None
        self._index: Optional[Dict[str, Any]] = None
        self._core_jsonl: Optional[List[Dict[str, Any]]] = None
        self._npc_jsonl: Optional[List[Dict[str, Any]]] = None
        self._keys_jsonl: Optional[List[Dict[str, Any]]] = None
    
    def get_index(self) -> Dict[str, Any]:
        """Get expedition index."""
        if self._index is None:
            self._index = load_expedition_index(self.repo_root)
        return self._index
    
    def get_template(self, expedition_key: str) -> Optional[Dict[str, Any]]:
        """Get expedition template by key."""
        if self._templates is None:
            self._templates = load_all_expedition_templates(self.repo_root)
        return self._templates.get(expedition_key)
    
    def get_all_templates(self) -> Dict[str, Dict[str, Any]]:
        """Get all expedition templates."""
        if self._templates is None:
            self._templates = load_all_expedition_templates(self.repo_root)
        return dict(self._templates)
    
    def get_core_jsonl(self) -> List[Dict[str, Any]]:
        """Get expeditions_core_v1.jsonl content."""
        if self._core_jsonl is None:
            self._core_jsonl = load_expeditions_core_jsonl(self.repo_root)
        return list(self._core_jsonl)
    
    def get_npc_jsonl(self) -> List[Dict[str, Any]]:
        """Get expeditions_npc_v1.jsonl content."""
        if self._npc_jsonl is None:
            self._npc_jsonl = load_expeditions_npc_jsonl(self.repo_root)
        return list(self._npc_jsonl)
    
    def get_keys_jsonl(self) -> List[Dict[str, Any]]:
        """Get expeditions_keys_v1.jsonl content."""
        if self._keys_jsonl is None:
            self._keys_jsonl = load_expeditions_keys_jsonl(self.repo_root)
        return list(self._keys_jsonl)
    
    def validate_content(self) -> Dict[str, Any]:
        """Validate expedition content structure.
        
        Returns:
            {
                "ok": bool,
                "errors": [...],
                "warnings": [...],
                "stats": {...}
            }
        """
        errors: List[str] = []
        warnings: List[str] = []
        
        index = self.get_index()
        items = index.get("items", [])
        if not isinstance(items, list):
            errors.append("expedition index.items is not a list")
            items = []
        
        templates = self.get_all_templates()
        indexed_keys = {item.get("key") for item in items if isinstance(item, dict)}
        template_keys = set(templates.keys())
        
        # Check for missing templates
        for key in indexed_keys:
            if key not in template_keys:
                errors.append(f"expedition {key} is in index but template not found")
        
        # Check for orphaned templates
        for key in template_keys:
            if key not in indexed_keys:
                warnings.append(f"expedition {key} template exists but not in index")
        
        # Validate template structure
        for key, template in templates.items():
            if not isinstance(template, dict):
                errors.append(f"expedition {key} template is not a dict")
                continue
            
            if "schema" not in template:
                warnings.append(f"expedition {key} missing schema field")
            
            if "steps" not in template:
                errors.append(f"expedition {key} missing steps field")
            
            steps = template.get("steps", [])
            if not isinstance(steps, list):
                errors.append(f"expedition {key} steps is not a list")
            elif len(steps) == 0:
                warnings.append(f"expedition {key} has no steps")
        
        return {
            "ok": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "stats": {
                "indexed_count": len(indexed_keys),
                "template_count": len(template_keys),
                "core_jsonl_count": len(self.get_core_jsonl()),
                "npc_jsonl_count": len(self.get_npc_jsonl()),
                "keys_jsonl_count": len(self.get_keys_jsonl()),
            }
        }


# Global singleton instance (lazy-loaded)
_global_index: Optional[ExpeditionContentIndex] = None


def get_expedition_content_index(repo_root: Optional[Path] = None) -> ExpeditionContentIndex:
    """Get or create global expedition content index."""
    global _global_index
    if _global_index is None:
        _global_index = ExpeditionContentIndex(repo_root)
    return _global_index
