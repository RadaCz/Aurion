"""Policy recommendations from ops outbox.

Purpose:
- Provide a deterministic, read-only bridge from SSOT ops events to "suggested actions".
- No side effects. No network. No wall-clock.

This is intended as a safe precursor to external automation (e.g., n8n):
external systems can consume recommendations, but committing changes remains governed
by existing command / proof gates.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


_SCHEMA = "policy_recommendations_v1"


def _read_events_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    out: List[Dict[str, Any]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


def _filter_outbox(events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    allow_prefixes = (
        "ORDER_",
        "PAYMENT_",
        "DELIVERY_",
        "DAO_",
        "ALLIANCE_",
        "WAR_",
        "RAID_",
        "TICK_",
    )
    out: List[Dict[str, Any]] = []
    for e in events:
        t = str(e.get("type") or "")
        if any(t.startswith(p) for p in allow_prefixes):
            out.append(e)
    # Deterministic order.
    out.sort(key=lambda d: (int(d.get("seq") or 0), str(d.get("type") or ""), str(d.get("order_id") or "")))
    return out


def _recommend_for_event(e: Dict[str, Any]) -> List[Dict[str, Any]]:
    t = str(e.get("type") or "")
    order_id = str(e.get("order_id") or "")

    recs: List[Dict[str, Any]] = []
    if t == "ORDER_CREATED":
        recs.append({"action": "notify", "target": "studio", "detail": {"order_id": order_id}})
        recs.append({"action": "create_ticket", "target": "ops", "detail": {"order_id": order_id}})
    elif t == "PAYMENT_CONFIRMED":
        recs.append({"action": "start_production", "target": "studio", "detail": {"order_id": order_id}})
    elif t == "DELIVERY_READY":
        recs.append({"action": "notify_delivery_ready", "target": "studio", "detail": {"order_id": order_id}})
    elif t == "DELIVERY_SHIPPED":
        recs.append({"action": "notify_delivery_shipped", "target": "studio", "detail": {"order_id": order_id}})
    return recs


def export_policy_recommendations(*, work_root: Path) -> Path:
    work_root = Path(work_root)
    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    events = _read_events_jsonl(work_root / "events.jsonl")
    outbox = _filter_outbox(events)

    recommendations: List[Dict[str, Any]] = []
    for e in outbox:
        recs = _recommend_for_event(e)
        if recs:
            recommendations.append(
                {
                    "seq": int(e.get("seq") or 0),
                    "type": str(e.get("type") or ""),
                    "order_id": str(e.get("order_id") or ""),
                    "recommendations": recs,
                }
            )

    payload: Dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": True,
        "events_total": len(events),
        "outbox_total": len(outbox),
        "recommendations_total": sum(len(x.get("recommendations") or []) for x in recommendations),
        "items": recommendations,
    }

    out_path = reports_dir / "policy_recommendations.json"
    out_path.write_text(canonical_dumps(payload), encoding="utf-8")
    return out_path


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--work-root", required=True)
    args = ap.parse_args()
    export_policy_recommendations(work_root=Path(args.work_root))


if __name__ == "__main__":
    main()
