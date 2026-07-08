"""Track B slice 1 — scout report localization.

scout_intel_v1 must emit stable i18n KEYS + structured params (not baked English
sentences) so the client renders fully localized. Deterministic: same inputs ->
identical keys/params. English is kept only as a fallback field.
"""

from __future__ import annotations

import re
from pathlib import Path

from game.mvp.scout_intel_v1 import build_scout_intel

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _tile(occupied=None, **kw):
    t = {"x": 5, "y": 0, "terrain_type": "forest", "resources": {"wood": 100, "food": 40}}
    if occupied is not None:
        t["occupied_by"] = occupied
    t.update(kw)
    return t


def test_scout_flavor_emits_i18n_keys_scouted_village():
    intel = build_scout_intel(tile=_tile(occupied="npc_village_0"), scouted=True,
                              defender={"troops": {"militia": 3}}, player_militia=5)
    tf = intel["target_flavor"]
    assert tf.get("title_key"), "scout flavor must carry a title_key"
    assert tf.get("hook_key"), "scout flavor must carry a hook_key"
    assert isinstance(tf.get("hook_params"), dict), "scout flavor must carry structured hook_params"
    # keys, not baked English, are the localization contract
    assert tf["title_key"].startswith("scout.title.")
    assert tf["hook_key"].startswith("scout.hook.")


def test_scout_flavor_keys_are_deterministic():
    args = dict(tile=_tile(occupied="npc_camp_0", terrain_type="hills",
                           resources={"iron": 60, "food": 5}),
                scouted=True, defender={"troops": {"militia": 20}}, player_militia=8)
    a = build_scout_intel(**args)["target_flavor"]
    b = build_scout_intel(**args)["target_flavor"]
    assert a["title_key"] == b["title_key"]
    assert a["hook_key"] == b["hook_key"]
    assert a["hook_params"] == b["hook_params"]
    # loot is structured bands (localizable), no English in params
    loot = a["hook_params"].get("loot")
    assert isinstance(loot, list)
    for it in loot:
        assert set(it.keys()) <= {"res", "band"}
        assert it["band"] in ("none", "low", "medium", "high")


def test_unscouted_flavor_has_generic_key():
    intel = build_scout_intel(tile=_tile(occupied="npc_village_0"), scouted=False,
                              defender=None, player_militia=5)
    tf = intel["target_flavor"]
    assert "unknown" in tf["title_key"].lower() or tf["title_key"].endswith("Village")


def test_frontend_module_and_wiring():
    src = _read("js/scout_flavor.js")
    for fn in ("scoutFlavorText", "scoutFlavorHook", "scoutFlavorTitle"):
        assert f"window.{fn}=" in src.replace(" ", ""), f"scout_flavor.js must export {fn}"
    assert "js/scout_flavor.js" in _read("play.html")
    # every scouted-flavor render path goes through the localizer, not raw flavor.hook
    for rel in ("js/army.js", "js/shell.js", "js/shell_rails.js", "js/world.js", "js/reports.js"):
        assert "scoutFlavor" in _read(rel), f"{rel} must render scout flavor via the localizer"


def test_scout_i18n_keys_parity_en_cs():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    keys = re.findall(r'"(scout\.(?:title|hook|threat|risk|loot)[A-Za-z._]*)"\s*:', en)
    assert len(keys) >= 20, "expected the full scout key set in en.js"
    for k in keys:
        assert f'"{k}"' in cs, f"cs.js missing scout key {k}"
