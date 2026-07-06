from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


def load_reason_map(repo_root: Path) -> Dict[str, str]:
    p = repo_root / "game" / "content" / "ui" / "reasons_v1.json"
    if not p.exists():
        return {}
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("UI_REASONS_READ_FAILED") from e
    if not isinstance(obj, dict) or str(obj.get("schema") or "") != "ui_reasons_v1":
        return {}
    reasons = obj.get("reasons")
    if not isinstance(reasons, dict):
        return {}
    out: Dict[str, str] = {}
    for k, v in sorted(reasons.items(), key=lambda kv: str(kv[0])):
        kk = str(k)
        out[kk] = str(v)
    return out


def render_reason(repo_root: Path, code: str) -> str:
    c = str(code or "")
    if not c:
        return ""
    mp = load_reason_map(repo_root)
    msg = mp.get(c)
    return str(msg) if isinstance(msg, str) and msg else c
