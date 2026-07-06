import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command


def _load_hero(workdir: Path, hero_id: str):
    h = json.loads((workdir / "heroes.json").read_text(encoding="utf-8"))
    items = h.get("items")
    assert isinstance(items, list)
    for it in items:
        if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
            return h, it
    raise AssertionError("hero not found")


def test_spell_scroll_use_tx_idempotent_v1(tmp_path: Path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    # Create player + hero via REGISTER.
    write_command(
        str(wd),
        player_id="tg_1",
        command_type="REGISTER",
        payload={"nickname": "p1", "village_name": "v1", "x": 0, "y": 0},
        client_request_id="tx_reg_1",
    )
    run_tick(str(wd), contract_path="")

    write_command(
        str(wd),
        player_id="tg_1",
        command_type="HERO_CREATE",
        payload={"class": "warrior"},
        client_request_id="tx_hero_1",
    )
    run_tick(str(wd), contract_path="")

    hero_id = "hero_tg_1"
    hdoc, hero = _load_hero(wd, hero_id)

    # Inject a scroll into hero inventory.
    inv = hero.get("inventory")
    if not isinstance(inv, list):
        inv = []
    inv.append({"type": "scroll", "key": "scroll_fortify", "qty": 1})
    hero["inventory"] = inv
    (wd / "heroes.json").write_text(json.dumps(hdoc, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Use scroll.
    write_command(
        str(wd),
        player_id="tg_1",
        command_type="SPELL_SCROLL_USE",
        payload={"hero_id": hero_id, "scroll_key": "scroll_fortify"},
        client_request_id="tx_scroll_1",
    )
    run_tick(str(wd), contract_path="")

    # After use: scroll consumed, spell learned, report exists.
    hdoc2, hero2 = _load_hero(wd, hero_id)
    inv2 = hero2.get("inventory")
    assert isinstance(inv2, list)
    assert [e for e in inv2 if isinstance(e, dict) and e.get("type") == "scroll" and e.get("key") == "scroll_fortify"] == []
    sb = hero2.get("spellbook")
    assert isinstance(sb, list)
    rep = wd / "reports" / "scroll_used_tx_scroll_1.json"
    assert rep.exists()
    rep_obj = json.loads(rep.read_text(encoding="utf-8"))
    assert rep_obj.get("schema") == "scroll_used_report_v1"
    assert rep_obj.get("scroll_key") == "scroll_fortify"
    assert rep_obj.get("spell_key") in sb

    # Idempotence: same tx should not double-consume.
    # Re-insert a scroll and ensure it stays after a deduped run.
    hdoc3, hero3 = _load_hero(wd, hero_id)
    inv3 = hero3.get("inventory")
    if not isinstance(inv3, list):
        inv3 = []
    inv3.append({"type": "scroll", "key": "scroll_fortify", "qty": 1})
    hero3["inventory"] = inv3
    (wd / "heroes.json").write_text(json.dumps(hdoc3, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(
        str(wd),
        player_id="tg_1",
        command_type="SPELL_SCROLL_USE",
        payload={"hero_id": hero_id, "scroll_key": "scroll_fortify"},
        client_request_id="tx_scroll_1",
    )
    run_tick(str(wd), contract_path="")

    _hdoc4, hero4 = _load_hero(wd, hero_id)
    inv4 = hero4.get("inventory")
    assert isinstance(inv4, list)
    assert len([e for e in inv4 if isinstance(e, dict) and e.get("type") == "scroll" and e.get("key") == "scroll_fortify"]) == 1
