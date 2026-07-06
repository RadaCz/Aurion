"""Hero squads (P50.5).

Deterministic, hero-owned storage for squad presets used by UI.

This module stores squads in hero_squads.json as the single source of truth.

Rules (MVP):
- A hero can have at most `squad_slots` squad presets.
- Each squad preset currently supports two unit types (militia, archer).
- The total number of units in a squad is capped to 8.
- Operations are deterministic: stable sort order; canonical JSON writes.

Data format (hero_squads.json):
{
  "schema": "hero_squads_v1",
  "heroes": {
    "<hero_id>": {
      "hero_id": "<hero_id>",
      "owner_id": "<player_id>",
      "items": [
        {"name": "raid1", "squad": {"militia": 4, "archer": 4}, "tactic": "raid", "gear": []}
      ]
    }
  }
}

NOTE: This file is part of the game layer (not the Studio layer). It is purely
local SSOT stored in the workdir for determinism/testing.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


_NAME_RE = re.compile(r"^[a-zA-Z0-9_\-]{1,32}$")
_TACTICS = {"raid", "defensive", "aggressive"}


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default
    return default


def _write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    tmp.replace(path)


def _hero_squads_path(workdir: str) -> Path:
    return Path(workdir) / "hero_squads.json"


def _heroes_path(workdir: str) -> Path:
    return Path(workdir) / "heroes.json"


def _get_doc(workdir: str) -> Dict[str, Any]:
    doc = _read_json(_hero_squads_path(workdir), {"schema": "hero_squads_v1", "heroes": {}})
    if not isinstance(doc, dict):
        doc = {"schema": "hero_squads_v1", "heroes": {}}
    if "heroes" not in doc or not isinstance(doc.get("heroes"), dict):
        doc["heroes"] = {}
    if not doc.get("schema"):
        doc["schema"] = "hero_squads_v1"
    return doc


def _set_doc(workdir: str, doc: Dict[str, Any]) -> None:
    _write_json_atomic(_hero_squads_path(workdir), doc)


def _normalize_int(v: Any, *, min_v: int = 0, max_v: int = 8) -> int:
    try:
        n = int(v)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        n = 0
    if n < min_v:
        n = min_v
    if n > max_v:
        n = max_v
    return n


def _load_heroes(workdir: str) -> Dict[str, Any]:
    doc = _read_json(_heroes_path(workdir), {"schema": "heroes_v1", "items": []})
    if not isinstance(doc, dict):
        return {"schema": "heroes_v1", "items": []}
    if not isinstance(doc.get("items"), list):
        doc["items"] = []
    if not doc.get("schema"):
        doc["schema"] = "heroes_v1"
    return doc


def _hero_slots_from_record(hero: Dict[str, Any]) -> int:
    # Prefer explicit field if present (added in P50.4)
    try:
        slots = int(hero.get("squad_slots") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        slots = 0
    if slots > 0:
        return slots
    # Derive from level
    try:
        lvl = int(hero.get("level") or 1)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        lvl = 1
    if lvl < 1:
        lvl = 1
    return 2 + ((lvl - 1) // 10)


def _resolve_hero_id(workdir: str, player_id: str, hero_id: Optional[str]) -> str:
    if hero_id:
        return str(hero_id)
    heroes = _load_heroes(workdir).get("items") or []
    for h in heroes:
        if isinstance(h, dict) and str(h.get("owner_id") or "") == str(player_id) and h.get("hero_id"):
            return str(h.get("hero_id"))
    # Fallback deterministic legacy id
    return f"hero_{player_id}"


def _require_hero_owned(workdir: str, player_id: str, hero_id: str) -> Dict[str, Any]:
    heroes = _load_heroes(workdir).get("items") or []
    for h in heroes:
        if isinstance(h, dict) and str(h.get("hero_id") or "") == str(hero_id):
            if str(h.get("owner_id") or "") != str(player_id):
                raise ValueError("hero_not_owned")
            return h
    raise ValueError("hero_not_found")


def validate_squad_payload(payload: Dict[str, Any]) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
    """Validate + normalize a squad preset payload.

    Expected input:
      {"name": str, "squad": {"militia": int, "archer": int}, "tactic": str, "gear": [..]}

    Enforced:
      militia + archer <= 8
      each unit count in [0..8]
    """
    if not isinstance(payload, dict):
        return False, "invalid_payload", None

    name = str(payload.get("name") or "").strip()
    if not name or not _NAME_RE.match(name):
        return False, "invalid_name", None

    squad = payload.get("squad")
    if not isinstance(squad, dict):
        squad = {}

    militia = _normalize_int(squad.get("militia"), min_v=0, max_v=8)
    archer = _normalize_int(squad.get("archer"), min_v=0, max_v=8)

    if (militia + archer) > 8:
        return False, "squad_too_large", None

    tactic = str(payload.get("tactic") or "raid").strip().lower()
    if tactic not in _TACTICS:
        return False, "invalid_tactic", None

    gear_raw = payload.get("gear")
    gear: List[str] = []
    if isinstance(gear_raw, list):
        for it in gear_raw[:50]:
            s = str(it or "").strip()
            if s:
                gear.append(s)

    norm = {
        "name": name,
        "squad": {"militia": militia, "archer": archer},
        "tactic": tactic,
        "gear": gear,
    }
    return True, None, norm


def list_squads(workdir: str, player_id: str, hero_id: Optional[str] = None) -> List[Dict[str, Any]]:
    hid = _resolve_hero_id(workdir, player_id, hero_id)
    # If hero exists, enforce ownership; if not, allow empty list
    try:
        _require_hero_owned(workdir, player_id, hid)
    except ValueError:
        return []

    doc = _get_doc(workdir)
    heroes = doc.get("heroes") or {}
    hrec = heroes.get(str(hid))
    if not isinstance(hrec, dict):
        return []
    if str(hrec.get("owner_id") or "") != str(player_id):
        return []
    items = hrec.get("items")
    if not isinstance(items, list):
        return []

    out: List[Dict[str, Any]] = []
    for it in items:
        if isinstance(it, dict) and it.get("name"):
            ok, _, norm = validate_squad_payload(it)
            if ok and norm is not None:
                out.append(norm)
    out.sort(key=lambda x: str(x.get("name") or ""))
    return out


def upsert_squad(workdir: str, player_id: str, preset: Dict[str, Any], hero_id: Optional[str] = None) -> List[Dict[str, Any]]:
    ok, err, norm = validate_squad_payload(preset)
    if not ok or norm is None:
        raise ValueError(err or "invalid_squad")

    hid = _resolve_hero_id(workdir, player_id, hero_id)
    hero = _require_hero_owned(workdir, player_id, hid)
    slots = _hero_slots_from_record(hero)

    doc = _get_doc(workdir)
    heroes = doc.get("heroes") or {}
    hrec = heroes.get(str(hid))
    if not isinstance(hrec, dict):
        hrec = {"hero_id": str(hid), "owner_id": str(player_id), "items": []}
        heroes[str(hid)] = hrec

    items = hrec.get("items")
    if not isinstance(items, list):
        items = []

    # remove existing by name
    name = str(norm.get("name") or "")
    items2 = [x for x in items if not (isinstance(x, dict) and str(x.get("name") or "") == name)]

    # enforce slot limit only when adding a new one
    if len(items2) >= int(slots):
        raise ValueError("hero_squad_slots_exceeded")

    items2.append(norm)
    items2 = [x for x in items2 if isinstance(x, dict) and x.get("name")]
    items2.sort(key=lambda x: str(x.get("name") or ""))

    hrec["items"] = items2
    doc["heroes"] = heroes
    _set_doc(workdir, doc)
    return items2


def delete_squad(workdir: str, player_id: str, name: str, hero_id: Optional[str] = None) -> List[Dict[str, Any]]:
    nm = str(name or "").strip()
    if not nm or not _NAME_RE.match(nm):
        raise ValueError("invalid_name")

    hid = _resolve_hero_id(workdir, player_id, hero_id)
    # If hero exists, enforce ownership; if not, allow empty list
    try:
        _require_hero_owned(workdir, player_id, hid)
    except ValueError:
        return []

    doc = _get_doc(workdir)
    heroes = doc.get("heroes") or {}
    hrec = heroes.get(str(hid))
    if not isinstance(hrec, dict):
        return []
    if str(hrec.get("owner_id") or "") != str(player_id):
        return []

    items = hrec.get("items")
    if not isinstance(items, list):
        return []

    items2 = [x for x in items if not (isinstance(x, dict) and str(x.get("name") or "") == nm)]
    items2 = [x for x in items2 if isinstance(x, dict) and x.get("name")]
    items2.sort(key=lambda x: str(x.get("name") or ""))
    hrec["items"] = items2
    doc["heroes"] = heroes
    _set_doc(workdir, doc)
    return items2
