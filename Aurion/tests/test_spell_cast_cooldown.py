import json

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(p):
    return json.loads(p.read_text(encoding="utf-8"))


def test_spell_cast_ok_then_cooldown_blocks(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Seed village + hero
    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    write_command(str(wd), "tg_1", "HERO_CREATE", {"class": "mage"}, client_request_id="h0")
    run_tick(str(wd), contract_path=str(contract))

    villages = _load_json(wd / "villages.json")
    vid = next(k for k, v in (villages.get("villages") or {}).items() if v.get("owner_id") == "tg_1")

    heroes = _load_json(wd / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("owner_id") == "tg_1")
    hero_id = hero["hero_id"]
    hero.setdefault("inventory", [])
    # Provide required scroll for spells_v1.json
    hero["inventory"].append({"item_id": "sc1", "type": "scroll", "key": "scroll_fortify", "qty": 2})
    hero["mana"] = 10
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Cast OK
    write_command(str(wd), "tg_1", "SPELL_CAST", {"hero_id": hero_id, "village_id": vid, "spell_key": "fortify_aura"}, client_request_id="sp1")
    run_tick(str(wd), contract_path=str(contract))

    reports = list((wd / "reports").glob("spell_*.json"))
    assert reports, "expected spell report"

    # Immediately cast again -> blocked by cooldown
    write_command(str(wd), "tg_1", "SPELL_CAST", {"hero_id": hero_id, "village_id": vid, "spell_key": "fortify_aura"}, client_request_id="sp2")
    run_tick(str(wd), contract_path=str(contract))
    ev = (wd / "events.jsonl").read_text(encoding="utf-8")
    assert "COMMAND_REJECTED" in ev
    assert "spell_cooldown" in ev
