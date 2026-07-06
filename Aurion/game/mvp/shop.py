from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


def _read_json(p: Path) -> Dict[str, Any]:
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {}


def load_catalog(repo_root: Path) -> Dict[str, Any]:
    """Load shop catalog (cosmetic-only, off-chain pricing)."""
    p = repo_root / "game" / "content" / "shop" / "catalog_v1.json"
    doc = _read_json(p)
    if not isinstance(doc, dict):
        return {"schema": "shop_catalog_v1", "items": []}
    doc.setdefault("schema", "shop_catalog_v1")
    doc.setdefault("pricing_model", "offchain")
    items = doc.get("items")
    if not isinstance(items, list):
        doc["items"] = []
    return doc
