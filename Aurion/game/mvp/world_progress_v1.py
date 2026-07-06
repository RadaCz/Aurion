"""World progress (v651): is the world actually advancing? — surfaced in the player flow.

Determinism rule: GAME TRUTH never depends on wall-clock; this read-path projection therefore does
NOT read wall-clock either. It surfaces the (deterministic) world tick, whether a ticker heartbeat
exists (mode), and the last ticker error. The CLIENT decides "frozen" by watching whether the tick
advances across refreshes — no server wall-clock needed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


def build_world_progress(workdir: str, *, world_tick: int) -> Dict[str, Any]:
    hb_path = Path(workdir) / "ops" / "ticker_heartbeat.json"
    mode = "unknown"
    last_error = None
    heartbeat_tick = None
    if hb_path.exists():
        hb = None
        try:
            hb = json.loads(hb_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeDecodeError) as e:
            _ = e
        if isinstance(hb, dict):
            mode = "ticker"
            last_error = hb.get("last_error")
            try:
                heartbeat_tick = int(hb.get("tick")) if hb.get("tick") is not None else None
            except (TypeError, ValueError):
                heartbeat_tick = None
    return {
        "schema": "world_progress_v1",
        "mode": mode,                       # "ticker" if a heartbeat exists, else "unknown"
        "tick": int(world_tick or 0),
        "heartbeat_tick": heartbeat_tick,
        "last_tick_error": last_error,
    }
