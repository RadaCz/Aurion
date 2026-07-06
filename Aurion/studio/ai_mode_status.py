"""Read the AI mode stamped into a custom_ai deliverable (v653).

Each custom_ai order writes ai_mode.json into its deliverable (studio/generators._gen_custom_ai). This
surfaces it for the order detail / UI badge so the customer is never told "live AI" when a deterministic
scaffold ran (or vice-versa).
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict


def read_ai_mode(workdir: str, order_id: str) -> Dict[str, Any]:
    """Return {mode, detail, model} for an order, or {mode:"n/a"} when there is no ai_mode marker
    (e.g. a non-AI template). Never raises."""
    path = os.path.join(str(workdir), "outputs", str(order_id), "project", "ai_mode.json")
    if not os.path.isfile(path):
        return {"mode": "n/a", "detail": "no ai_mode marker (not a custom_ai deliverable)", "model": ""}
    doc = None
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError, UnicodeDecodeError) as e:
        _ = e
    if not isinstance(doc, dict):
        return {"mode": "unknown", "detail": "ai_mode.json unreadable", "model": ""}
    return {
        "mode": str(doc.get("ai_mode") or "unknown"),
        "detail": str(doc.get("detail") or ""),
        "model": str(doc.get("model") or ""),
    }
