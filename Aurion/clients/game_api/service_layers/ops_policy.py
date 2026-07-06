from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Set


def load_protected_endpoints(repo_root: Path) -> Set[str]:
    """OPS-only: endpoints requiring elevated permission."""
    p = repo_root / "data" / "protected_actions_v1.json"
    if not p.exists():
        return set()
    try:
        raw = p.read_text(encoding="utf-8")
    except OSError:
        return set()
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return set()
    if not isinstance(obj, dict):
        return set()
    eps = obj.get("endpoints")
    if not isinstance(eps, list):
        return set()
    out: Set[str] = set()
    for x in eps:
        if isinstance(x, str):
            if x:
                out.add(x)
        else:
            out.add(str(x))
    return out


class RateLimiter:
    """OPS-only sliding window limiter for write endpoints."""

    def __init__(self) -> None:
        self._bucket: Dict[str, List[float]] = {}

    def allow(self, workdir: Path, key: str) -> bool:
        p = workdir / "ops" / "policy.json"
        if not p.exists():
            return True
        try:
            raw = p.read_text(encoding="utf-8")
            obj = json.loads(raw)
        except (OSError, json.JSONDecodeError):
            return True
        rl = obj.get("rate_limit") if isinstance(obj, dict) else None
        if not isinstance(rl, dict) or not bool(rl.get("enabled", False)):
            return True
        try:
            per_min = int(rl.get("per_minute", 60))
        except (TypeError, ValueError):
            per_min = 60
        per_min = max(1, min(600, per_min))

        # IMPORTANT: use a monotonic clock so ops rate limiting is not affected
        # by wall-clock adjustments. This is intentionally not persisted.
        now = time.monotonic()
        window = 60.0
        arr = self._bucket.get(key, [])
        arr = [t for t in arr if (now - t) <= window]
        if len(arr) >= per_min:
            self._bucket[key] = arr
            return False
        arr.append(now)
        self._bucket[key] = arr
        return True


def vs_ui_hide(workdir: Path) -> Dict[str, bool]:
    """OPS-only vertical slice UI hide map."""
    wc_path = workdir / "world_config.json"
    if not wc_path.exists():
        return {}
    try:
        raw = wc_path.read_text(encoding="utf-8")
        wc = json.loads(raw)
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(wc, dict):
        return {}
    vs = wc.get("vertical_slice")
    if not isinstance(vs, dict) or not bool(vs.get("enabled", False)):
        return {}
    ui_hide = vs.get("ui_hide")
    if not isinstance(ui_hide, dict):
        return {}
    out: Dict[str, bool] = {}
    for k, v in ui_hide.items():
        out[str(k)] = bool(v)
    return out


def vs_is_hidden(workdir: Path, key: str) -> bool:
    return bool(vs_ui_hide(workdir).get(str(key), False))
