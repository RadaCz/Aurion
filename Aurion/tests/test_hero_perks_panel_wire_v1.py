"""LOCK (Phase C2, 2026-07-28): the hidden perks system (19 perks in
game/content/heroes/perks_v1.json, HERO_BUY_PERK + HERO_PERK_SPEND commands
in the engine) had zero player-visible surface. This test pins the wire:

  1. status_cli hero summary exposes perks_owned, perk_ranks,
     perk_points_total, perk_points_spent, perk_points_available;
  2. the totals follow the same rule tick_runner uses when spending
     (total = max(0, level-1, earned); available = max(0, total-spent));
  3. play.html loads perks_panel.js so the module is available in the
     Army tab, and army.js mounts it under the gear-panel wrap;
  4. the perks catalog file the panel fetches is a valid perks_v1
     document with 19 entries covering all three paths
     (utility/damage/tank) — future content drops that break the schema
     fail here first.
"""

from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _write_hero(tmp_path: Path, *, level: int, owned: list[str],
                ranks: dict[str, int], spent: int, earned: int = 0) -> None:
    xp = max(0, level - 1) * 100
    hero = {
        "hero_id": "hero_p1",
        "owner_id": "p1",
        "class": "warrior",
        "level": int(level),
        "xp": int(xp),
        "perks_owned": list(owned),
        "perk_ranks": dict(ranks),
        "perk_points_spent": int(spent),
        "perk_points_earned": int(earned),
    }
    (tmp_path / "heroes.json").write_text(
        json.dumps({"schema": "heroes_v0", "items": [hero]}, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _load_hero_summary(tmp_path: Path):
    from game.mvp.status_cli import _load_hero_for_player
    return _load_hero_for_player(tmp_path, player_id="p1", tick=1)


def test_hero_summary_exposes_perk_fields_v1(tmp_path) -> None:
    _write_hero(tmp_path, level=3,
                owned=["PERK_FORESTER_I"], ranks={"PERK_FORESTER_I": 1},
                spent=1, earned=0)
    summ = _load_hero_summary(tmp_path)
    # The Army panel reads these five keys — all five must exist.
    for key in ("perks_owned", "perk_ranks",
                "perk_points_total", "perk_points_spent", "perk_points_available"):
        assert key in summ, f"missing key {key} in hero summary: {sorted(summ.keys())}"
    assert summ["perks_owned"] == ["PERK_FORESTER_I"], summ["perks_owned"]
    assert summ["perk_ranks"] == {"PERK_FORESTER_I": 1}, summ["perk_ranks"]


def test_perk_points_total_matches_engine_rule_v1(tmp_path) -> None:
    # tick_runner spends against total = max(0, level-1, earned).
    # Level 1 → 0 points (no perks yet); level 3 → 2 points; level 3 with
    # earned=5 (event reward) → 5 points.
    _write_hero(tmp_path, level=1, owned=[], ranks={}, spent=0)
    s1 = _load_hero_summary(tmp_path)
    assert s1["perk_points_total"] == 0, s1["perk_points_total"]
    assert s1["perk_points_available"] == 0, s1["perk_points_available"]

    _write_hero(tmp_path, level=3, owned=[], ranks={}, spent=0)
    s3 = _load_hero_summary(tmp_path)
    assert s3["perk_points_total"] == 2, s3["perk_points_total"]
    assert s3["perk_points_available"] == 2, s3["perk_points_available"]

    _write_hero(tmp_path, level=3, owned=["PERK_FORESTER_I"],
                ranks={"PERK_FORESTER_I": 1}, spent=1)
    sp = _load_hero_summary(tmp_path)
    assert sp["perk_points_total"] == 2, sp["perk_points_total"]
    assert sp["perk_points_spent"] == 1, sp["perk_points_spent"]
    assert sp["perk_points_available"] == 1, sp["perk_points_available"]

    _write_hero(tmp_path, level=3, owned=[], ranks={}, spent=0, earned=5)
    se = _load_hero_summary(tmp_path)
    assert se["perk_points_total"] == 5, se["perk_points_total"]


def test_play_html_loads_perks_panel_module_v1() -> None:
    html = (ROOT / "aurion_web" / "play.html").read_text(encoding="utf-8")
    # play.html loads perks_panel.js AFTER gear_panel.js so gear_panel's
    # helpers stay defined before army.js reaches the perks-inline block.
    assert 'js/perks_panel.js' in html, "play.html does not load perks_panel.js"
    gear_idx = html.index('js/gear_panel.js')
    perks_idx = html.index('js/perks_panel.js')
    assert gear_idx < perks_idx, "perks_panel.js must be loaded after gear_panel.js"


def test_army_js_mounts_perks_panel_under_gear_v1() -> None:
    army = (ROOT / "aurion_web" / "js" / "army.js").read_text(encoding="utf-8")
    assert 'renderHeroPerksPanel' in army, \
        "army.js does not call renderHeroPerksPanel — perks panel invisible"
    assert 'army-hero-perks-panel-inline' in army, \
        "army.js is missing the perks inline wrap testid"
    # Mount order must be gear → perks so the two panels read as one cluster.
    gear_idx = army.index('army-hero-gear-panel-inline')
    perks_idx = army.index('army-hero-perks-panel-inline')
    assert gear_idx < perks_idx, "gear panel must mount before perks panel"


def test_every_shipped_perk_has_i18n_name_key_v1() -> None:
    # C5-review pin. _perksNameLabel humanized PERK_WARRIOR_GRIT_I →
    # "Warrior Grit I" as an English-only fallback; every shipped perk
    # now has perks.name.<ID> in en.js AND cs.js so CS players see a
    # Czech name, not the humanized English string.
    import re, json as _j
    from pathlib import Path as _P
    root = _P(__file__).resolve().parents[1]
    catalog = _j.loads((root / "game" / "content" / "heroes" / "perks_v1.json").read_text(encoding="utf-8"))
    perk_ids = sorted(catalog.get("perks", {}).keys())
    assert len(perk_ids) >= 15, len(perk_ids)
    for locale in ("en", "cs"):
        text = (root / "aurion_web" / "i18n" / f"{locale}.js").read_text(encoding="utf-8")
        keys = set(re.findall(r'"(perks\.name\.[A-Z0-9_]+)"\s*:', text))
        missing = sorted(pid for pid in perk_ids if f"perks.name.{pid}" not in keys)
        assert not missing, (
            f"{locale}.js is missing perks.name.<ID> keys for {len(missing)} shipped perks — "
            f"the JS humanizer fallback would leak English into the {locale} locale.\n"
            f"Missing: " + ", ".join(missing)
        )


def test_perk_effect_labels_are_i18n_keys_v1() -> None:
    # C5-review pin. _perksEffectDescr used to build strings like
    # "+5% wood" inline — English regardless of locale. Every effect
    # rendered by the panel now flows through perks.effect.<key>.
    import re
    from pathlib import Path as _P
    root = _P(__file__).resolve().parents[1]
    js = (root / "aurion_web" / "js" / "perks_panel.js").read_text(encoding="utf-8")
    # The refactor must have replaced the hardcoded strings with a
    # localized helper; the old "% wood"/"% clay" literals disappear.
    for banned in ('"% wood"', '"% clay"', '"% iron"', '"% food"',
                   '"% defense"', '" cooldown"', '" spell cd"', '" scan radius"'):
        assert banned not in js, (
            "perks_panel.js still contains hardcoded English effect literal "
            f"{banned!r}; it must resolve via perks.effect.* i18n keys"
        )
    # And the required effect keys must exist in both locales.
    needed = [
        "perks.effect.production_wood_milli",
        "perks.effect.production_clay_milli",
        "perks.effect.production_iron_milli",
        "perks.effect.production_food_milli",
        "perks.effect.defense_milli",
        "perks.effect.cooldown_delta",
        "perks.effect.spell_cooldown_delta",
        "perks.effect.scan_radius_bonus",
    ]
    for locale in ("en", "cs"):
        text = (root / "aurion_web" / "i18n" / f"{locale}.js").read_text(encoding="utf-8")
        for k in needed:
            assert f'"{k}"' in text, f"{locale}.js missing {k}"


def test_no_english_leak_in_cs_perks_path_v1() -> None:
    # Playtester pin (2026-07-29): cs.js shipped "perks.path.utility":
    # "Utility" — English word leaked to the CS perks section header.
    # Every path label must be non-English in cs.js.
    import re
    from pathlib import Path as _P
    root = _P(__file__).resolve().parents[1]
    cs = (root / "aurion_web" / "i18n" / "cs.js").read_text(encoding="utf-8")
    for path in ("utility", "damage", "tank"):
        m = re.search(rf'"perks\.path\.{path}":\s*"([^"]+)"', cs)
        assert m, f"cs.js missing perks.path.{path}"
        v = m.group(1)
        # A CS translation must not equal the English word verbatim.
        english = {"utility": "Utility", "damage": "Damage", "tank": "Tank"}[path]
        assert v != english, (
            f"cs.js perks.path.{path} = {v!r} — English word leaked into CS locale. "
            f"Playtester finding 2026-07-29. Replace with a Czech word."
        )


def test_perks_peek_shown_in_soft_locked_army_v1() -> None:
    # Playtester pin (2026-07-29): perks panel was totally invisible in
    # the soft-locked Army state (no barracks yet), zero discoverability.
    # renderArmyComingSoon now renders a peek block referencing the perk
    # system so a fresh player at least sees the ladder exists.
    import re
    from pathlib import Path as _P
    root = _P(__file__).resolve().parents[1]
    army = (root / "aurion_web" / "js" / "army.js").read_text(encoding="utf-8")
    # The peek block must live inside renderArmyComingSoon and expose a
    # queryable testid; the copy comes from perks.peek.title/body i18n keys.
    m = re.search(r'function renderArmyComingSoon\(\)\{(.+?)\n\}', army, flags=re.S)
    assert m, "renderArmyComingSoon not found in army.js"
    body = m.group(1)
    assert 'army-perks-peek' in body, \
        "renderArmyComingSoon missing army-perks-peek testid — perks are still invisible in soft-lock"
    assert 'perks.peek.title' in body and 'perks.peek.body' in body, \
        "renderArmyComingSoon peek must use i18n keys, not raw English"
    for locale in ("en", "cs"):
        text = (root / "aurion_web" / "i18n" / f"{locale}.js").read_text(encoding="utf-8")
        assert '"perks.peek.title"' in text and '"perks.peek.body"' in text, \
            f"{locale}.js missing perks.peek.* keys"


def test_perks_catalog_is_valid_v1() -> None:
    pp = ROOT / "game" / "content" / "heroes" / "perks_v1.json"
    doc = json.loads(pp.read_text(encoding="utf-8"))
    assert doc.get("schema") == "perks_v1", doc.get("schema")
    perks = doc.get("perks") or {}
    assert isinstance(perks, dict) and len(perks) >= 15, len(perks)
    # Every perk defines path, class_gate (list), requires_level (int), effects (list).
    paths_seen = set()
    for pid, pd in perks.items():
        assert isinstance(pd, dict), pid
        assert pd.get("path") in ("utility", "damage", "tank"), (pid, pd.get("path"))
        paths_seen.add(pd["path"])
        cg = pd.get("class_gate")
        assert isinstance(cg, list) and cg, (pid, cg)
        assert isinstance(pd.get("requires_level"), int), (pid, pd.get("requires_level"))
        assert isinstance(pd.get("effects"), list), (pid, pd.get("effects"))
    # Phase B introduced perks along all three paths; the panel groups by path,
    # so the panel would show an empty section if a path went missing.
    assert paths_seen == {"utility", "damage", "tank"}, paths_seen
