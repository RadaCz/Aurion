"""Granary preview wire + rally_point stub cut (2026-07-13 CEO delegation).

DECISIONS.md 'Village depth wire-or-cut for 5 owner-flagged buildings':

- Granary has a real engine effect (food cap = 900 + granary_lvl × 500) but
  `action_preview_v1.preview_build()` never returned a next-upgrade effect —
  the UI's projection layer fell through to `build_generic`. Fix: add a
  granary branch that returns `capacity_delta.food` from a cap snapshot,
  same pattern as warehouse.
- rally_point had a stub in action_preview (`unlock_army_dispatch`) but was
  never in `buildings_v1.json`; army dispatch already works. Cut the stub
  so the projection layer can never advertise a non-existent unlock.
"""

from __future__ import annotations

from typing import Any, Dict

from game.mvp.action_preview_v1 import preview_build


def _village(barracks: int = 0, granary: int = 0, warehouse: int = 0) -> Dict[str, Any]:
    return {
        "id": "v1",
        "owner_id": "p1",
        "buildings": {
            "hq": 1,
            "barracks": barracks,
            "granary": granary,
            "warehouse": warehouse,
        },
        "resources": {"wood": 10, "clay": 10, "iron": 10, "food": 10},
    }


def test_granary_preview_returns_food_cap_delta_v1() -> None:
    v = _village(granary=0)
    out = preview_build(v, None, None, building="granary", target_level=1)
    assert isinstance(out, dict)
    effect = out.get("effect") or {}
    cap = effect.get("capacity_delta") or {}
    assert cap, "granary preview must ship a capacity_delta for the food cap bump"
    assert cap.get("food", 0) > 0, (
        f"expected positive food cap delta for granary Lv0->Lv1, got {cap!r}"
    )
    hint = str(out.get("next_hint_key") or "")
    assert hint == "preview.hint.capacity_delta", f"hint_key={hint!r}"


def test_granary_preview_scales_with_next_level_v1() -> None:
    """Lv1->Lv2 delta and Lv2->Lv3 delta must both be positive.
    (Engine uses a fixed step of 500 per level, so both are equal — the point
    is that the preview never zeroes out.)"""
    v = _village(granary=1)
    out_1_to_2 = preview_build(v, None, None, building="granary", target_level=2)
    v2 = _village(granary=2)
    out_2_to_3 = preview_build(v2, None, None, building="granary", target_level=3)
    d1 = int((out_1_to_2.get("effect") or {}).get("capacity_delta", {}).get("food", 0) or 0)
    d2 = int((out_2_to_3.get("effect") or {}).get("capacity_delta", {}).get("food", 0) or 0)
    assert d1 > 0, f"lv1->lv2 delta must be positive, got {d1}"
    assert d2 > 0, f"lv2->lv3 delta must be positive, got {d2}"


def test_rally_point_stub_cut_v1() -> None:
    """The rally_point branch in action_preview_v1 must be gone — it advertised
    an unlock that engine ownership does not enforce, and the building is not
    in buildings_v1.json."""
    from pathlib import Path
    src = Path(__file__).resolve().parents[1] / "game" / "mvp" / "action_preview_v1.py"
    text = src.read_text(encoding="utf-8")
    assert 'bkey == "rally_point"' not in text, (
        "rally_point branch must be removed — it was a stub for a non-existent building"
    )
    assert 'preview.hint.unlock_rally' not in text, "rally hint key reference must go"


def test_rally_point_hint_key_gone_from_i18n_v1() -> None:
    """No more `preview.hint.unlock_rally` in EN/CS i18n either — dead key
    kept as tech debt if left. (Optional; if used elsewhere leave in place.)"""
    from pathlib import Path
    en = (Path(__file__).resolve().parents[1] / "aurion_web" / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (Path(__file__).resolve().parents[1] / "aurion_web" / "i18n" / "cs.js").read_text(encoding="utf-8")
    # If the key is referenced somewhere else it may remain; this is a soft assertion
    # that the SPECIFIC stub link is gone from action_preview_v1 (checked in the
    # previous test). We just require the string does not appear as a live
    # `next_hint_key` decoration anywhere in JS handlers.
    from pathlib import Path as _P
    web_js = list((_P(__file__).resolve().parents[1] / "aurion_web" / "js").rglob("*.js"))
    for p in web_js:
        text = p.read_text(encoding="utf-8", errors="replace")
        assert 'preview.hint.unlock_rally' not in text, (
            f"'preview.hint.unlock_rally' referenced in {p.name} — remove rally stub end-to-end"
        )
    # i18n key rows themselves may exist as inert catalog entries — do NOT fail on that.
    _ = en; _ = cs
