"""Surface: weapon -> unit. Units render as real parchment figurines carrying the
weapon identity the backend already knows (units_v1.json / gear_roles_v1.json),
not emoji/abstract blobs. Static source/asset/data contracts (default dev lane).

Presentation surfacing only: no new mechanic, no balance, no resolver change.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_unit_figurine_module_exists_and_exports():
    src = _read("js/unit_figurine.js")
    for fn in ("unitFigurineHtml", "unitWeaponChipHtml", "unitWeaponId"):
        assert f"window.{fn}=" in src, f"unit_figurine.js must export {fn}"


def test_weapon_identity_matches_backend_gear_roles():
    """The UI weapon per role must agree with gear_roles_v1.json's from_unit — the
    backend's own mapping, not an invented one."""
    roles = json.loads((ROOT / "game/content/gear/gear_roles_v1.json").read_text(encoding="utf-8"))["roles"]
    # backend truth: which base unit each role upgrades from
    assert roles["phalanx"]["from_unit"] == "militia"
    assert roles["reaver"]["from_unit"] == "militia"
    assert roles["ranger"]["from_unit"] == "archer"
    assert roles["assassin"]["from_unit"] == "archer"
    src = _read("js/unit_figurine.js")
    # base weapons: spear infantry / bow ranged / recon dagger (units_v1.json tags)
    assert '"militia":"spear"' in src.replace(" ", "")
    assert '"archer":"bow"' in src.replace(" ", "")
    assert '"scout":"dagger"' in src.replace(" ", "")
    # role weapons consistent with the base unit they come from
    r = src.replace(" ", "")
    assert '"phalanx":"spear"' in r and '"reaver":"sword"' in r  # both from militia infantry
    assert '"ranger":"bow"' in r  # from archer
    assert '"assassin":"dagger"' in r  # from archer, fast striker


def test_figurine_svgs_exist_in_parchment_palette():
    """Real weapon figurines (parchment/wood/gold), not the retired navy badges."""
    for name in ("unit_militia.svg", "unit_archer.svg", "unit_defender.svg", "unit_scout.svg"):
        p = WEB / "assets/ui" / name
        assert p.is_file(), f"missing figurine {name}"
        svg = p.read_text(encoding="utf-8")
        # retired dark-navy palette must be gone
        assert "#1a2840" not in svg and "#6fb7ff" not in svg, f"{name} still uses navy palette"
        # carries the parchment/wood/ink/gold vocabulary
        assert any(c in svg for c in ("#6a5030", "#3a2810", "#5a4830", "#c89830", "#8a7858")), \
            f"{name} not in parchment palette"


def test_figurines_wired_across_army_and_combat():
    army = _read("js/army.js")
    combat = _read("js/combat.js")
    assert "unitFigurineHtml(" in army, "army roster/squad must render figurines"
    assert "unitFigurineHtml(" in combat, "combat preview must render figurines"
    # weapon identity is surfaced to the player somewhere in the army screen
    assert "unitWeaponChipHtml(" in army or "unitWeaponChipHtml(" in combat


def test_figurine_module_loaded_in_play_html():
    html = (WEB / "play.html").read_text(encoding="utf-8")
    assert "js/unit_figurine.js" in html


def test_weapon_i18n_keys_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("weapon.spear", "weapon.sword", "weapon.bow", "weapon.dagger", "army.weaponIdentity"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"


def test_figurine_css_present():
    css = _read("aurion-shell.css")
    assert ".unit-fig" in css and ".unit-weapon-chip" in css
