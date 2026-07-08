"""Player craft->equip UI (Brief C) — close the golden-path dead-end.

Backend already crafts (CRAFT_UNIT_GEAR, instant) but the recipes were never
surfaced, so there was no craft UI. This adds a READ-ONLY craftable-recipes
surface to the squad_gear projection and a Forge craft panel that posts
CRAFT_UNIT_GEAR (instant — no queue, the D3 crown-jewel gate is untouched).

Backend projection test + static UI/i18n contract.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _fn_body(src: str, header: str) -> str:
    i = src.index(header)
    start = src.index("{", i)
    depth = 0
    for j in range(start, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[start : j + 1]
    raise AssertionError(f"unbalanced braces after {header!r}")


# --- backend: recipes are surfaced (read-only) so a craft UI is possible ------

def test_projection_surfaces_craftable_recipes():
    from game.mvp.tick_runner import init_workdir
    from game.gear.squad_gear_projection_v1 import squad_gear_projection

    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        init_workdir(str(wd), seed=1, season_length_ticks=100)
        villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
        vid = pid = None
        for v_id, v in (villages.get("villages") or {}).items():
            pid = str(v.get("owner_id") or "")
            vid = v_id
            v.setdefault("buildings", {})["workshop"] = 1
            v["resources"] = {"wood": 500, "clay": 500, "iron": 500, "food": 500}
            break
        (wd / "villages.json").write_text(json.dumps(villages), encoding="utf-8")
        # unlock a real unit-gear blueprint for this player
        items = json.loads((wd / "items.json").read_text(encoding="utf-8")) if (wd / "items.json").exists() else {"players": {}}
        items.setdefault("players", {}).setdefault(pid, {})["unlocked_blueprints"] = ["bp/unit_spear_t1"]
        (wd / "items.json").write_text(json.dumps(items), encoding="utf-8")

        proj = squad_gear_projection(workdir=str(wd), player_id=pid, village_id=vid,
                                     repo_root=ROOT)
        craftable = proj.get("craftable")
        assert isinstance(craftable, list) and craftable, "projection must surface craftable recipes"
        spear = next((c for c in craftable if c.get("blueprint_id") == "bp/unit_spear_t1"), None)
        assert spear is not None, "the unlocked recipe must be craftable"
        assert spear.get("output_item_id", "").startswith("unitgear/")
        assert isinstance(spear.get("inputs"), dict) and spear["inputs"]
        assert spear.get("affordable") is True and spear.get("unlocked") is True and spear.get("workshop_ok") is True


# --- UI: the Forge craft panel posts CRAFT_UNIT_GEAR (instant) ----------------

def test_craft_panel_renders_recipes_with_cost_and_cta():
    src = _read("js/squad_workshop.js")
    assert "function squadWsCraftBox" in src
    body = _fn_body(src, "function squadWsCraftBox")
    assert "craftable" in body
    assert 'squad-ws-craft' in body
    assert "squad-ws-craft-cost" in body  # cost chips (affordable/short)
    assert "squad.craftCta" in body


def test_craft_posts_craft_unit_gear_instant():
    src = _read("js/squad_workshop.js")
    assert "function doSquadCraft" in src
    body = _fn_body(src, "function doSquadCraft")
    assert "CRAFT_UNIT_GEAR" in body
    assert "blueprint_id" in body


def test_craft_ui_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("squad.craftTitle", "squad.craftCta", "squad.craftNeedWorkshop"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
