"""salvage_suggestion_v1 + craft_suggestion_v1 + player_flow loot loop."""

from game.mvp.salvage_suggestion_v1 import compute_salvage_suggestion, ensure_demo_salvage_item, DEMO_ITEM_ID
from game.mvp.craft_suggestion_v1 import compute_craft_shard_suggestion
from game.mvp.player_flow_v1 import build_player_flow
from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def test_ensure_demo_salvage_item(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    sugg = ensure_demo_salvage_item(workdir=str(wd), player_id="p1")
    assert sugg is not None
    assert sugg["item_id"] == DEMO_ITEM_ID
    assert compute_salvage_suggestion(workdir=str(wd), player_id="p1") is not None


def test_salvage_flow_produces_shards(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    write_command(str(wd), "p1", "FOUND_VILLAGE", {}, client_request_id="fv")
    write_command(str(wd), "p1", "HERO_CREATE", {"class": "warrior"}, client_request_id="hc")
    run_tick(str(wd), contract_path=str(contract))
    ensure_demo_salvage_item(workdir=str(wd), player_id="p1")
    sugg = compute_salvage_suggestion(workdir=str(wd), player_id="p1")
    assert sugg
    write_command(str(wd), "p1", "SALVAGE_ITEM",
                  {"hero_id": sugg["hero_id"], "item_id": sugg["item_id"]}, client_request_id="salv")
    run_tick(str(wd), contract_path=str(contract))
    # One salvage yields 1-2 shards; the gear-law recipe needs 10-12. The
    # suggestion must stay silent until the craft can actually succeed
    # (2026-07-20: an always-on suggestion produced an always-rejected primary
    # CTA — shard_recipe_missing_shards x289 in one corridor run).
    assert compute_craft_shard_suggestion(workdir=str(wd), player_id="p1") is None
    # Top the hero up to the real recipe cost -> the suggestion appears.
    import json as _json
    from pathlib import Path as _Path
    from game.gear.gear_law import load_gear_law_contract, hero_shard_recipe_required
    law = load_gear_law_contract(repo_root=_Path(__file__).resolve().parents[1])
    need = int(hero_shard_recipe_required(law=law, token="uncommon_shard"))
    hdoc = _json.loads((wd / "heroes.json").read_text(encoding="utf-8"))
    for h in hdoc.get("items") or []:
        if str(h.get("owner_id") or "") == "p1":
            h.setdefault("rarity_shards", {})["uncommon_shard"] = int(need)
    (wd / "heroes.json").write_text(_json.dumps(hdoc, sort_keys=True) + "\n", encoding="utf-8")
    craft = compute_craft_shard_suggestion(workdir=str(wd), player_id="p1")
    assert craft is not None
    assert craft["rarity"] == "common" and craft["need"] == need


def test_player_flow_salvage_action():
    pf = build_player_flow({
        "tick": 100, "village_id": "v1",
        "village": {"resources": {"wood": 100, "clay": 50, "iron": 50, "food": 100}, "buildings": {}},
        "troops": {"militia": 5}, "queues": {"build": [], "train": []},
        "economy_pressure": [], "player_feed": [], "target_deck": [],
        "quest_rail": {"active_id": "t2_salvage_hero_gear", "label": "Salvage", "description": "x",
                       "cta": {"action": "tab:inventory"}},
        "salvage_suggestion": {"hero_id": "hero_p1", "item_id": "x1", "label": "Rozlož Rusty Blade"},
    }, player_id="p1")
    assert any(a.get("id") == "salvage_item" for a in pf["available_actions"])
