import json

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(p):
    return json.loads(p.read_text(encoding="utf-8"))


def test_shards_salvage_then_craft_succeeds(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Seed village + hero
    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    write_command(str(wd), "tg_1", "HERO_CREATE", {"class": "warrior"}, client_request_id="h0")
    run_tick(str(wd), contract_path=str(contract))

    villages = _load_json(wd / "villages.json")
    vid = next(k for k, v in (villages.get("villages") or {}).items() if v.get("owner_id") == "tg_1")

    # Ensure workshop exists (craft gate)
    v = villages["villages"][vid]
    v.setdefault("buildings", {})
    v["buildings"]["workshop"] = 1
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    heroes = _load_json(wd / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("owner_id") == "tg_1")
    hero_id = hero["hero_id"]
    hero.setdefault("inventory", [])

    # Add blueprint + exact mats required by bp_scout_lens
    hero["inventory"].append({"item_id": "bp1", "type": "blueprint", "key": "bp_scout_lens", "qty": 1})
    hero["inventory"].append({"item_id": "m1", "type": "salvage", "key": "iron_scrap", "qty": 2})
    hero["inventory"].append({"item_id": "m2", "type": "salvage", "key": "leather_strip", "qty": 1})

    # Add a SQUAD_GEAR equipment item.
    # Gear Law forbids salvaging squad gear (tier keys), so this must be rejected.
    hero["inventory"].append({"item_id": "eq1", "type": "equipment", "key": "wall_spikes_t1", "qty": 1, "source": {"kind": "test"}})

    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # 1) craft must FAIL without shards
    write_command(
        str(wd),
        "tg_1",
        "CRAFT_ITEM",
        {"hero_id": hero_id, "village_id": vid, "blueprint_key": "bp_scout_lens", "materials": {"iron_scrap": 2, "leather_strip": 1}},
        client_request_id="c0",
    )
    run_tick(str(wd), contract_path=str(contract))
    ev = (wd / "events.jsonl").read_text(encoding="utf-8")
    assert "COMMAND_REJECTED" in ev
    assert "missing_shards" in ev

    # 2) salvage must be rejected by Gear Law (SQUAD_GEAR is never salvageable)
    # Snapshot events before salvage tick (so we can attribute new events to salvage).
    ev_lines_before = (wd / "events.jsonl").read_text(encoding="utf-8").splitlines()

    write_command(str(wd), "tg_1", "SALVAGE_ITEM", {"hero_id": hero_id, "item_id": "eq1"}, client_request_id="s0")
    run_tick(str(wd), contract_path=str(contract))

    # Read events incrementally: the previous tick emitted COMMAND_REJECTED for craft.
    # This tick must emit a salvage-specific reject event, not rely on earlier log lines.
    # Re-read after this tick and parse only the newly appended events.
    ev_lines_after = (wd / "events.jsonl").read_text(encoding="utf-8").splitlines()
    new_lines = ev_lines_after[len(ev_lines_before):]
    new_events = []
    for ln in new_lines:
        try:
            new_events.append(json.loads(ln))
        except (json.JSONDecodeError, TypeError, ValueError):
            continue

    def _etype(e):
        if isinstance(e, dict):
            return str(e.get("type") or e.get("event_type") or "")
        return ""

    def _reason_blob(e):
        try:
            return json.dumps(e, sort_keys=True)
        except (TypeError, ValueError):
            return ""

    assert any(_etype(e) == "ITEM_SALVAGE_REJECTED" for e in new_events), "expected ITEM_SALVAGE_REJECTED event in new tick"
    assert any("gear_law_squad_salvage_forbidden" in _reason_blob(e) for e in new_events), "expected gear law reason in salvage reject event"

    heroes = _load_json(wd / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("hero_id") == hero_id)
    shards = hero.get("shards") or {}
    assert int(shards.get("shard_t1") or 0) == 0

    # Reject path must write an audit report.
    reject_reports = list((wd / "reports").glob("gear_law_reject_*.json"))
    assert reject_reports, "expected gear law reject report"

    # With Gear Law, tier shards are NOT obtained via salvaging squad gear.
    # For this crafting-loop test, we grant the required tier shard explicitly.
    heroes = _load_json(wd / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("hero_id") == hero_id)
    hero.setdefault("shards", {})
    hero["shards"]["shard_t1"] = 1
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # 3) craft now succeeds
    write_command(
        str(wd),
        "tg_1",
        "CRAFT_ITEM",
        {"hero_id": hero_id, "village_id": vid, "blueprint_key": "bp_scout_lens", "materials": {"iron_scrap": 2, "leather_strip": 1}},
        client_request_id="c1",
    )
    r = run_tick(str(wd), contract_path=str(contract))

    # confirm craft happened via report presence
    reports = list((wd / "reports").glob("craft_*.json"))
    assert reports, "expected craft report"

    heroes = _load_json(wd / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("hero_id") == hero_id)
    shards = hero.get("shards") or {}
    assert int(shards.get("shard_t1") or 0) == 0
