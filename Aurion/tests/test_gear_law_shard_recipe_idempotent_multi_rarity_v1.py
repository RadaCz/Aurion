import json
from pathlib import Path

from game.client_writer import write_command
from game.gear.gear_law import hero_shard_recipe_required, load_gear_law_contract
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(p):
    return json.loads(p.read_text(encoding="utf-8"))


def test_gear_law_shard_recipe_is_idempotent_for_multiple_rarities(tmp_path):
    cases = [
        ("common", "uncommon_shard"),
        ("rare", "epic_shard"),
        ("epic", "legendary_shard"),
    ]

    for rarity, token in cases:
        wd = tmp_path / f"w_{rarity}"
        wd.mkdir()
        init_workdir(str(wd), seed=1, season_length_ticks=30)

        contract = wd / "contract.json"
        contract.write_text("{}", encoding="utf-8")

        write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
        write_command(str(wd), "tg_1", "HERO_CREATE", {"class": "warrior"}, client_request_id="h0")
        run_tick(str(wd), contract_path=str(contract))

        heroes = _load_json(wd / "heroes.json")
        hero = next(x for x in (heroes.get("items") or []) if x.get("owner_id") == "tg_1")
        hero_id = hero["hero_id"]

        # Seed enough shards per contract (token-specific requirements may vary).
        repo_root = Path(__file__).resolve().parents[1]
        law = load_gear_law_contract(repo_root=repo_root)
        need = int(hero_shard_recipe_required(law=law, token=str(token)))
        hero["rarity_shards"] = {token: int(need)}
        (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        write_command(
            str(wd),
            "tg_1",
            "CRAFT_HERO_GEAR_FROM_SHARDS",
            {"hero_id": hero_id, "rarity": rarity},
            client_request_id="r0",
        )
        run_tick(str(wd), contract_path=str(contract))

        heroes_after = _load_json(wd / "heroes.json")
        hero_after = next(x for x in (heroes_after.get("items") or []) if x.get("hero_id") == hero_id)
        assert int((hero_after.get("rarity_shards") or {}).get(token) or 0) == 0

        inv = _load_json(wd / "inventory.json")
        items = inv.get("items") or []
        assert isinstance(items, list)
        assert len(items) == 1
        item_id = str(items[0].get("item_id") or "")
        assert item_id

        rep_path = wd / "reports" / f"hero_shard_recipe_{item_id}.json"
        rep_before = rep_path.read_text(encoding="utf-8")

        write_command(
            str(wd),
            "tg_1",
            "CRAFT_HERO_GEAR_FROM_SHARDS",
            {"hero_id": hero_id, "rarity": rarity},
            client_request_id="r0",
        )
        run_tick(str(wd), contract_path=str(contract))

        heroes_after2 = _load_json(wd / "heroes.json")
        hero_after2 = next(x for x in (heroes_after2.get("items") or []) if x.get("hero_id") == hero_id)
        assert int((hero_after2.get("rarity_shards") or {}).get(token) or 0) == 0

        inv2 = _load_json(wd / "inventory.json")
        items2 = inv2.get("items") or []
        assert isinstance(items2, list)
        assert len(items2) == 1
        assert str(items2[0].get("item_id") or "") == item_id

        rep_after = rep_path.read_text(encoding="utf-8")
        assert rep_after == rep_before
