from __future__ import annotations

"""Studio product catalog V1 loader.

This module exists as a stable import surface for tools and the HTTP API.
The authoritative data is studio/catalog_v1.json.

Determinism requirements:
  - UTF-8 read
  - JSON object returned as-is (callers must avoid non-deterministic iteration)
"""

import json
from pathlib import Path
from typing import Any, Dict


def load_product_catalog_v1(*, repo_root: Path | None = None) -> Dict[str, Any]:
    """Load studio/catalog_v1.json.

    Args:
        repo_root: repository root path. If None, inferred from this module location.
    """

    root = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parents[1]
    p = root / "studio" / "catalog_v1.json"
    obj = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(obj, dict) or str(obj.get("schema") or "") != "studio_catalog_v1":
        raise ValueError("invalid_studio_catalog_v1")
    return obj
