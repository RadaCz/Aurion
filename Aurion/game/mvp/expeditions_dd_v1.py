"""Expeditions D&D mode adapter (plural module name).

The runtime (tick_runner.py) imports ``game.mvp.expeditions_dd_v1``.
The implementation of the D&D node graph currently lives in
``game.mvp.expedition_dd_v1`` (singular).

This file is a thin, deterministic, file-backed adapter that provides the
expected entry points used by tick_runner:

  - ``dd_start_run(workdir, tick, player_id, expedition_id)``
  - ``dd_apply_choice(workdir, tick, player_id, expedition_id, choice_id)``

State is stored under ``workdir/ops/expeditions_dd_runs_v1.json`` using
canonical serialization.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps

from game.mvp.expedition_dd_v1 import apply_choice as _apply_choice
from game.mvp.expedition_dd_v1 import create_run as _create_run
from game.mvp.expedition_dd_v1 import load_nodes as _load_nodes
from game.mvp.expedition_dd_v1 import normalize_run_state as _normalize_run_state


def _runs_path(workdir: str) -> Path:
    return Path(workdir) / "ops" / "expeditions_dd_runs_v1.json"


def _load_runs(workdir: str) -> Dict[str, Any]:
    p = _runs_path(workdir)
    if not p.exists():
        return {"schema": "expeditions_dd_runs_v1", "runs": {}}
    try:
        import json

        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {"schema": "expeditions_dd_runs_v1", "runs": {}}
    if not isinstance(doc, dict):
        return {"schema": "expeditions_dd_runs_v1", "runs": {}}
    runs = doc.get("runs")
    if not isinstance(runs, dict):
        runs = {}
    return {"schema": "expeditions_dd_runs_v1", "runs": runs}


def _save_runs(workdir: str, doc: Dict[str, Any]) -> None:
    p = _runs_path(workdir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(canonical_dumps(doc), encoding="utf-8")


def _infer_tier(expedition_id: str) -> str:
    s = str(expedition_id).lower()
    if "t3" in s:
        return "t3"
    if "t2" in s:
        return "t2"
    return "t1"


def _node_choices(tier: str, node_id: str) -> List[Dict[str, Any]]:
    nodes_doc = _load_nodes()
    tiers = nodes_doc.get("tiers") if isinstance(nodes_doc.get("tiers"), dict) else {}
    tier_data = tiers.get(tier) if isinstance(tiers, dict) else {}
    nodes_map = tier_data.get("nodes") if isinstance(tier_data, dict) else {}
    node = nodes_map.get(node_id) if isinstance(nodes_map, dict) else {}
    choices_raw = node.get("choices") if isinstance(node, dict) else []
    out: List[Dict[str, Any]] = []
    if isinstance(choices_raw, list):
        for ch in choices_raw:
            if isinstance(ch, dict):
                out.append({
                    "id": str(ch.get("id") or ""),
                    "text": str(ch.get("text") or ""),
                })
    out.sort(key=lambda d: (str(d.get("id") or ""), str(d.get("text") or "")))
    return out


def dd_start_run(workdir: str, tick: int, player_id: str, expedition_id: str) -> Dict[str, Any]:
    """Start (or replay) a DD expedition run."""
    doc = _load_runs(workdir)
    runs = doc["runs"]
    key = f"{player_id}:{expedition_id}"

    existing = runs.get(key)
    if isinstance(existing, dict):
        run_n = _normalize_run_state(existing)
        if run_n.get("owner_id") == str(player_id) and run_n.get("expedition_id") == str(expedition_id):
            node_id = str(run_n.get("current_node") or "")
            return {
                "ok": True,
                "idempotent": True,
                "node_id": node_id,
                "choices": _node_choices(str(run_n.get("tier") or "t1"), node_id),
            }

    try:
        tier = _infer_tier(expedition_id)
        run = _create_run(expedition_id=str(expedition_id), owner_id=str(player_id), tier=tier, start_tick=int(tick))
        run_n = _normalize_run_state(run)
    except (AssertionError, ValueError, TypeError) as e:
        return {"ok": False, "code": "EXPEDITION_DD_START_FAILED", "detail": str(e)}

    runs[key] = run_n
    _save_runs(workdir, doc)
    node_id = str(run_n.get("current_node") or "")
    return {
        "ok": True,
        "idempotent": False,
        "node_id": node_id,
        "choices": _node_choices(str(run_n.get("tier") or "t1"), node_id),
    }


def dd_apply_choice(workdir: str, tick: int, player_id: str, expedition_id: str, choice_id: str) -> Dict[str, Any]:
    """Apply a choice to a DD run."""
    doc = _load_runs(workdir)
    runs = doc["runs"]
    key = f"{player_id}:{expedition_id}"

    existing = runs.get(key)
    if not isinstance(existing, dict):
        return {"ok": False, "code": "EXPEDITION_DD_NOT_FOUND", "detail": "run not found"}

    run_n = _normalize_run_state(existing)
    if run_n.get("status") == "RESOLVED":
        return {"ok": True, "resolved": True, "effects": [], "idempotent": True}

    try:
        run_new, effects = _apply_choice(run_n, str(choice_id), tick=int(tick))
        run_new_n = _normalize_run_state(run_new)
    except (AssertionError, ValueError, TypeError) as e:
        return {"ok": False, "code": "EXPEDITION_DD_CHOICE_FAILED", "detail": str(e)}

    runs[key] = run_new_n
    _save_runs(workdir, doc)

    node_id = str(run_new_n.get("current_node") or "")
    resolved = bool(run_new_n.get("status") == "RESOLVED")
    out: Dict[str, Any] = {
        "ok": True,
        "resolved": resolved,
        "effects": effects,
        "idempotent": False,
    }
    if not resolved:
        out["new_node"] = {
            "id": node_id,
            "choices": _node_choices(str(run_new_n.get("tier") or "t1"), node_id),
        }
    return out
