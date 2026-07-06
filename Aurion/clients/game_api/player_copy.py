"""Player-facing copy helpers for Aurion Game API.

This module is intentionally small, deterministic, and side-effect free.
It converts raw command identifiers into first-session player text while
preserving raw command identifiers in debug/action fields outside player copy.

v14: build copy is contextual. VILLAGE_BUILD_START no longer always says
"Farm construction started"; it uses the command payload/state delta when a
building identifier is available, and falls back to a generic construction line.
"""

from __future__ import annotations

from typing import Any, Mapping

_SCHEMA = "player_action_copy_v1"

_RAW_COMMAND_TOKENS: tuple[str, ...] = (
    "VILLAGE_BUILD_START",
    "TRAVEL_START",
    "MAP_ACTION",
    "SCOUT",
)

_GENERIC_SUBMITTED_SUFFIX = " submitted"
_GENERIC_NEXT_HINTS: tuple[str, ...] = (
    "open reports or continue advancing ticks.",
    "open reports or continue advancing ticks",
)

_BUILDING_LABELS: dict[str, str] = {
    "farm": "Farm",
    "crop_field": "Farm",
    "field": "Farm",
    "lumberyard": "Lumberyard",
    "woodcutter": "Lumberyard",
    "clay_pit": "Clay pit",
    "iron_mine": "Iron mine",
    "warehouse": "Storage",
    "storage": "Storage",
    "granary": "Granary",
    "barracks": "Barracks",
    "armory": "Armory",
    "forge": "Forge",
    "library": "Library",
    "workshop": "Workshop",
    "wall": "Wall",
    "hq": "Town Hall",
    "town_hall": "Town Hall",
}

_UPGRADE_WORD_BUILDINGS: frozenset[str] = frozenset({"warehouse", "storage", "granary", "wall", "hq", "town_hall"})

_ACTION_COPY: dict[str, tuple[str, str]] = {
    "TRAVEL_START": (
        "Your party started moving to the selected tile.",
        "Open Reports to review the travel result, then choose the next nearby tile to explore.",
    ),
    "SCOUT": (
        "Your explorers are checking the selected tile.",
        "Open Reports for the exploration result, then decide whether to move, raid, or keep exploring.",
    ),
    "MAP_ACTION": (
        "The map action was accepted.",
        "Open Reports for the outcome, then follow the next recommended action.",
    ),
}


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def _contains_raw_or_generic(text: str) -> bool:
    upper = str(text or "").upper()
    if any(token in upper for token in _RAW_COMMAND_TOKENS):
        return True
    lowered = str(text or "").strip().lower()
    if lowered in _GENERIC_NEXT_HINTS:
        return True
    return upper.endswith(_GENERIC_SUBMITTED_SUFFIX.upper())


def _mapping_or_empty(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _first_non_empty_mapping_text(*, keys: tuple[str, ...], sources: tuple[Mapping[str, Any], ...]) -> str:
    for source in sources:
        for key in keys:
            value = _clean_text(source.get(key))
            if value:
                return value
    return ""


def _normalize_building_id(value: Any) -> str:
    raw = _clean_text(value).lower().replace("-", "_").replace(" ", "_")
    while "__" in raw:
        raw = raw.replace("__", "_")
    return raw.strip("_")


def _building_label(building_id: str) -> str:
    key = _normalize_building_id(building_id)
    if not key:
        return ""
    if key in _BUILDING_LABELS:
        return _BUILDING_LABELS[key]
    return " ".join(part.capitalize() for part in key.split("_") if part)


def _build_copy(*, command_payload: Mapping[str, Any], state_delta: Mapping[str, Any]) -> tuple[str, str]:
    nested_building = _mapping_or_empty(command_payload.get("building"))
    nested_delta_building = _mapping_or_empty(state_delta.get("building"))
    building_id = _first_non_empty_mapping_text(
        keys=("building", "building_id", "building_type", "id", "type", "target_building"),
        sources=(command_payload, state_delta, nested_building, nested_delta_building),
    )
    normalized = _normalize_building_id(building_id)
    label = _building_label(normalized)
    if not label:
        summary = "Construction started."
    elif normalized in _UPGRADE_WORD_BUILDINGS or int(state_delta.get("to_level") or 0) > 1:
        summary = f"{label} upgrade started."
    else:
        summary = f"{label} construction started."
    return summary, "Open the map and explore a nearby tile while your build queue runs."


def build_last_action_player_copy(
    *,
    action_type: str,
    existing_summary: Any = "",
    existing_next_hint: Any = "",
    reason_code: Any = "",
    state_delta: Any = None,
    command_payload: Any = None,
) -> dict[str, Any]:
    """Return deterministic player-facing text for a command result.

    Inputs:
      action_type: raw internal command identifier.
      existing_summary/existing_next_hint: optional current text from deeper game code.
      reason_code: optional rejection or status code, preserved for diagnostics.
      state_delta: optional state delta object, used only as explicit evidence.
      command_payload: optional command payload, used for contextual build labels.

    Outputs:
      dict with schema, summary, next_hint, reason_code, state_delta.

    Determinism:
      Pure function, no I/O, no wall-clock, no random, no mutation of inputs.
    """
    cmd = _clean_text(action_type).upper()
    summary = _clean_text(existing_summary)
    next_hint = _clean_text(existing_next_hint)
    delta: Mapping[str, Any]
    if isinstance(state_delta, Mapping):
        delta = dict(state_delta)
    else:
        delta = {}
    payload: Mapping[str, Any]
    if isinstance(command_payload, Mapping):
        payload = dict(command_payload)
    else:
        payload = {}

    if cmd == "VILLAGE_BUILD_START":
        default_summary, default_hint = _build_copy(command_payload=payload, state_delta=delta)
    else:
        default_summary, default_hint = _ACTION_COPY.get(
            cmd,
            (
                "Your action was accepted.",
                "Open Reports for the result, then follow the next recommended action.",
            ),
        )

    if not summary or _contains_raw_or_generic(summary):
        summary = default_summary
    if not next_hint or _contains_raw_or_generic(next_hint):
        next_hint = default_hint

    return {
        "schema": _SCHEMA,
        "summary": summary,
        "next_hint": next_hint,
        "reason_code": _clean_text(reason_code),
        "state_delta": dict(delta),
        "copy_surface": "last_action_report",
    }


def build_quick_action_player_copy(cmd_type: str, payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Player copy for accepted quick/* commands (last_action_report accepted stage)."""
    cmd = _clean_text(cmd_type).upper()
    pl = dict(payload) if isinstance(payload, Mapping) else {}
    bld = _normalize_building_id(pl.get("building") or "")
    unit = _clean_text(pl.get("unit") or "units") or "units"
    try:
        cnt = int(pl.get("count") or 0)
    except (TypeError, ValueError):
        cnt = 0
    tx, ty = pl.get("to_x"), pl.get("to_y")

    if cmd in ("BUILD", "VILLAGE_BUILD_START"):
        label = _building_label(bld) or "building"
        summary = f"{label} queued — finishes in a few ticks."
        next_hint = "Watch the build queue in Village, then build again or train units."
        return {
            "schema": _SCHEMA,
            "summary": summary,
            "next_hint": next_hint,
            "summary_key": "lar.build_queued",
            "summary_params": {"building": label},
            "next_hint_key": "lar.build_next",
            "reason_code": "",
            "state_delta": {},
            "copy_surface": "last_action_report",
        }
    if cmd == "TRAIN":
        summary = f"Training {cnt or ''} {unit} queued — see Reports for the exact outcome.".replace("  ", " ")
        next_hint = "When training completes, units appear in Army — then scout or raid from the map."
        return {
            "schema": _SCHEMA,
            "summary": summary,
            "next_hint": next_hint,
            "summary_key": "lar.train_queued",
            "summary_params": {"count": cnt, "unit": unit},
            "next_hint_key": "lar.train_next",
            "reason_code": "",
            "state_delta": {},
            "copy_surface": "last_action_report",
        }
    if cmd == "SCOUT_SEND":
        summary = f"Scout sent to ({tx},{ty}) — results arrive after the next tick."
        next_hint = "After scouting, consider a raid on a weak target."
        return {
            "schema": _SCHEMA,
            "summary": summary,
            "next_hint": next_hint,
            "summary_key": "lar.scout_sent",
            "summary_params": {"x": tx, "y": ty},
            "next_hint_key": "lar.scout_next",
            "reason_code": "",
            "state_delta": {},
            "copy_surface": "last_action_report",
        }
    if cmd == "ATTACK":
        summary = "Raid dispatched — battle report arrives after the tick."
        next_hint = "Open Reports for loot and casualties."
        return {
            "schema": _SCHEMA,
            "summary": summary,
            "next_hint": next_hint,
            "summary_key": "lar.attack_sent",
            "next_hint_key": "lar.attack_next",
            "reason_code": "",
            "state_delta": {},
            "copy_surface": "last_action_report",
        }
    summary = f"{cmd or 'Action'} accepted."
    next_hint = "Open Reports for the outcome."
    return {
        "schema": _SCHEMA,
        "summary": summary,
        "next_hint": next_hint,
        "reason_code": "",
        "state_delta": {},
        "copy_surface": "last_action_report",
    }


def quick_action_summary(cmd_type: str, payload: Mapping[str, Any] | None = None) -> tuple[str, str]:
    """Return (summary, next_hint) for an accepted quick action."""
    doc = build_quick_action_player_copy(cmd_type, payload)
    return str(doc.get("summary") or ""), str(doc.get("next_hint") or "")


__all__ = ["build_last_action_player_copy", "build_quick_action_player_copy", "quick_action_summary"]
