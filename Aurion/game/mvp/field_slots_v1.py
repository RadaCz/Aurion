"""Per-slot field identity v1 — one field slot, one level, one upgrade target.

The village truth keeps `buildings[<type>]` as the AGGREGATE level per building
type (the economy reads it and stays byte-identical). This module adds the
thinnest per-slot truth on top: `village["field_slots"] = {"<ring_index>": level}`
for the 18 resource-field ring slots, so upgrading one crop field no longer
looks like upgrading all crop fields.

Invariant (tested): for every field type,
    sum(field_slots[i] for i of that type) == buildings[type]

Deterministic rules:
  - Derivation for pre-slot villages distributes the aggregate round-robin
    across the type's slots in ascending ring order (L//n each, first L%n
    slots +1).
  - A completed build without an explicit slot goes to the lowest-level slot
    of its type (ties -> lowest ring index).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# Must mirror aurion_web/js/village.js FIELD_RING_PATTERN (guard-tested).
FIELD_RING_PATTERN: List[str] = [
    "lumberyard", "lumberyard", "lumberyard", "lumberyard",
    "clay_pit", "clay_pit", "clay_pit", "clay_pit", "clay_pit",
    "iron_mine", "iron_mine", "iron_mine", "iron_mine",
    "crop_field", "crop_field", "crop_field", "crop_field", "crop_field",
]
FIELD_TYPES = tuple(sorted(set(FIELD_RING_PATTERN)))


def slots_for_type(building: str) -> List[int]:
    return [i for i, b in enumerate(FIELD_RING_PATTERN) if b == str(building)]


def derive_field_slots(buildings: Dict[str, Any]) -> Dict[str, int]:
    """Deterministically distribute aggregate levels across ring slots."""
    out: Dict[str, int] = {}
    b = buildings if isinstance(buildings, dict) else {}
    for btype in FIELD_TYPES:
        idxs = slots_for_type(btype)
        total = max(0, int(b.get(btype) or 0))
        n = len(idxs)
        base, extra = divmod(total, n)
        for j, i in enumerate(idxs):
            out[str(i)] = base + (1 if j < extra else 0)
    return out


def _valid_slots(village: Dict[str, Any]) -> Optional[Dict[str, int]]:
    raw = village.get("field_slots")
    if not isinstance(raw, dict):
        return None
    slots: Dict[str, int] = {}
    for i, btype in enumerate(FIELD_RING_PATTERN):
        try:
            slots[str(i)] = max(0, int(raw.get(str(i)) or 0))
        except (TypeError, ValueError):
            return None
    # Reject drifted state (e.g. legacy builds applied without the slot hook):
    # per-type sums must match the aggregate, else re-derive deterministically.
    b = village.get("buildings") if isinstance(village.get("buildings"), dict) else {}
    for btype in FIELD_TYPES:
        agg = max(0, int(b.get(btype) or 0))
        if sum(slots[str(i)] for i in slots_for_type(btype)) != agg:
            return None
    return slots


def ensure_field_slots(village: Dict[str, Any]) -> Dict[str, int]:
    """Return valid per-slot truth, deriving (and storing) it when absent/drifted."""
    slots = _valid_slots(village)
    if slots is None:
        slots = derive_field_slots(village.get("buildings") or {})
        village["field_slots"] = slots
    return slots


def valid_slot_for(building: str, slot_index: Any) -> Optional[int]:
    """Validate a requested ring slot for a building type (None when invalid)."""
    try:
        i = int(slot_index)
    except (TypeError, ValueError):
        return None
    if 0 <= i < len(FIELD_RING_PATTERN) and FIELD_RING_PATTERN[i] == str(building):
        return i
    return None


def pick_auto_slot(slots: Dict[str, int], building: str) -> Optional[int]:
    """Lowest-level slot of the type, ties -> lowest ring index (deterministic)."""
    idxs = slots_for_type(building)
    if not idxs:
        return None
    return min(idxs, key=lambda i: (int(slots.get(str(i)) or 0), i))


def apply_completed_build(village: Dict[str, Any], building: str,
                          slot_index: Any = None) -> Optional[int]:
    """Credit one completed build level to exactly one ring slot.

    Call BEFORE the aggregate `buildings[building]` is bumped so derivation for
    pre-slot villages still matches the old aggregate. Non-field buildings are
    ignored (single-identity interior buildings need no slot truth).
    Returns the ring index credited, or None.
    """
    btype = str(building or "")
    if btype not in FIELD_TYPES:
        return None
    slots = ensure_field_slots(village)
    i = valid_slot_for(btype, slot_index)
    if i is None:
        i = pick_auto_slot(slots, btype)
    if i is None:
        return None
    slots[str(i)] = int(slots.get(str(i)) or 0) + 1
    village["field_slots"] = slots
    return i


def project_field_slots(village: Dict[str, Any]) -> Dict[str, int]:
    """Read-only projection for status (derives without mutating truth)."""
    if not isinstance(village, dict):
        return {}
    slots = _valid_slots(village)
    if slots is not None:
        return dict(slots)
    return derive_field_slots(village.get("buildings") or {})
