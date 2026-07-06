"""Player-facing last_action_report writer (gameflow feed).

Kept OUT of service.py so the gameflow feed can grow without bloating the monolith
(see docs/SERVICE_PY_RULES.md + tests/test_service_size_contract_v1.py). The HTTP
handler calls write_quick_action_report() after an accepted quick/* command so the
player sees a result in the Reports panel even before the tick resolves.
This is an OPS artifact (reports/<player>_last_action.json) — not truth.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict

from clients.game_api.player_copy import build_quick_action_player_copy, quick_action_summary


def write_quick_action_report(*, workdir: str, player_id: str, cmd_type: str,
                              payload: Dict[str, Any], tick: int,
                              filename_fn: Callable[[str], str]) -> None:
    """Write a last_action_report_v1 for an accepted quick action (ok=True)."""
    pl = payload if isinstance(payload, dict) else {}
    copy = build_quick_action_player_copy(str(cmd_type), pl)
    lar_dir = Path(workdir) / "reports"
    lar_dir.mkdir(parents=True, exist_ok=True)
    doc: Dict[str, Any] = {
        "schema": "last_action_report_v1", "ok": True, "status": "ok",
        "lifecycle": "accepted",
        "action_type": str(cmd_type), "player_id": str(player_id),
        "tick": int(tick),
        "summary": str(copy.get("summary") or ""),
        "next_hint": str(copy.get("next_hint") or ""),
        "state_delta": {},
    }
    for key in ("summary_key", "summary_params", "next_hint_key", "next_hint_params"):
        if copy.get(key) is not None:
            doc[key] = copy[key]
    cid = pl.get("client_request_id")
    if cid:
        doc["client_request_id"] = str(cid)
    if str(cmd_type) == "TRAIN":
        try:
            doc["requested_count"] = int(pl.get("count") or pl.get("amount") or 0)
        except (TypeError, ValueError):
            doc["requested_count"] = 0
    (lar_dir / filename_fn(str(player_id))).write_text(
        json.dumps(doc, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


__all__ = ["quick_action_summary", "write_quick_action_report"]
