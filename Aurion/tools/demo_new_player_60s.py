"""Demo: New Player in 60 seconds (CLI).

Creates a fresh deterministic workdir, queues a minimal command script, runs
ticks, and leaves a workdir that contains:
  - a registered player with a village
  - a farm build queued/applied
  - trained troops
  - an attack against the default NPC village
  - report + replay artifacts (when produced by the engine)

This is a deterministic *demo script*. It does not change core truth logic.

Exit codes:
  0 OK
  2 bad inputs
  4 execution failure
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# ensure repo root on sys.path (Windows-friendly)
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run
from game.mvp.world_config import load_world_config, save_world_config
from game.world.map_generator import get_tile
from game.gear import gear_law as gear_law_mod


def _read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _find_player_hero_id(workdir: Path, player_id: str) -> str:
    """Return deterministic hero_id for the player.

    Runtime SSOT for heroes is heroes.json (alpha layer). Demo stays audit-friendly:
    it validates the hero exists on disk.
    """
    hero_id = f"hero_{str(player_id)}"
    hd = _read_json(workdir / "heroes.json")
    items = hd.get("items") if isinstance(hd, dict) else None
    if not isinstance(items, list):
        raise RuntimeError("bad_heroes_json")
    for it in items:
        if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
            return hero_id
    raise RuntimeError("missing_hero")


def _enable_dungeon_runs(workdir: Path) -> None:
    cfg = load_world_config(str(workdir))
    if not isinstance(cfg, dict):
        cfg = {"schema": "world_config_v1"}
    d = cfg.get("dungeon") if isinstance(cfg.get("dungeon"), dict) else {}
    d["run_enabled"] = True
    # squad_cap opt-out (2026-07-20): the demo predates the P10 cap and drives
    # mass parties; its subject is the 60s gear loop, not party size.
    d["squad_cap"] = 100000
    cfg["dungeon"] = d
    cfg.setdefault("schema", "world_config_v1")
    save_world_config(str(workdir), cfg)


def _find_dungeon_pois(*, world_seed: str, limit: int = 60) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for x in range(-60, 61):
        for y in range(-60, 61):
            t = get_tile(x, y, world_seed)
            poi = t.get("poi") if isinstance(t, dict) else None
            if isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon":
                # Demo prefers low tier (no key gate) to keep the onboarding loop smooth.
                tier = int(poi.get("tier") or 1)
                if tier >= 3:
                    continue
                out.append((int(x), int(y)))
                if len(out) >= int(limit):
                    return out
    return out


def _any_equipment_items(workdir: Path, *, kind: str | None = None) -> list[dict]:
    p = workdir / "inventory.json"
    if not p.exists():
        return []
    inv = _read_json(p)
    items = inv.get("items") if isinstance(inv, dict) else None
    if not isinstance(items, list):
        return []
    out: list[dict] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        if str(it.get("type") or "") != "equipment":
            continue
        if kind is not None:
            src = it.get("source") if isinstance(it.get("source"), dict) else {}
            if str(src.get("kind") or "") != str(kind):
                continue
        out.append(it)
    return out


def _top_up_demo_troops(workdir: Path, *, village_id: str, militia: int, archer: int) -> None:
    """Deterministic demo helper.

    This does not change runtime truth logic; it prepares a workdir snapshot so
    the demo loop can focus on showing gameplay.
    """
    vdoc = _read_json(workdir / "villages.json")
    vmap = vdoc.get("villages") if isinstance(vdoc, dict) else None
    if not isinstance(vmap, dict) or str(village_id) not in vmap:
        raise RuntimeError("missing_village_for_topup")
    v = vmap.get(str(village_id))
    if not isinstance(v, dict):
        raise RuntimeError("bad_village_doc")
    v["troops"] = {"militia": int(militia), "archer": int(archer), "scout": 0}
    vmap[str(village_id)] = v
    vdoc["villages"] = vmap
    (workdir / "villages.json").write_text(
        json.dumps(vdoc, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _rarity_to_token(*, rarity: str, law: dict) -> str:
    try:
        tok = str(gear_law_mod.hero_salvage_yield_token(rarity=str(rarity), law=law) or "").strip()
    except (AssertionError, OSError, ValueError, TypeError, KeyError):
        tok = ""
    if not tok:
        return ""
    tokens = law.get("hero_shard_token_order") if isinstance(law.get("hero_shard_token_order"), list) else []
    if tok not in [str(x) for x in tokens if isinstance(x, str)]:
        return ""
    return tok


def _find_player_village_id(workdir: Path, player_id: str) -> str:
    v = _read_json(workdir / "villages.json")
    vmap = v.get("villages")
    if not isinstance(vmap, dict):
        raise RuntimeError("bad_villages_json")
    for vid, vv in vmap.items():
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == str(player_id):
            return str(vid)
    raise RuntimeError("missing_player_village")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True, help="target workdir (will be created if missing)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--season_length_ticks", type=int, default=30)
    ap.add_argument("--player_id", default="demo")
    ap.add_argument("--nickname", default="Demo")
    ap.add_argument("--village_name", default="DemoVillage")
    ap.add_argument("--x", type=int, default=0)
    ap.add_argument("--y", type=int, default=0)
    ap.add_argument("--train_unit", default="militia")
    ap.add_argument("--train_count", type=int, default=5)
    ap.add_argument("--ticks_after_register", type=int, default=1)
    ap.add_argument("--ticks_after_build_train", type=int, default=3)
    ap.add_argument("--ticks_after_attack", type=int, default=5)
    ap.add_argument("--include_gear_loop", action="store_true", help="also run dungeon->salvage->craft gear loop")
    args = ap.parse_args()

    wd = Path(str(args.workdir)).resolve()
    wd.mkdir(parents=True, exist_ok=True)

    game_contract = Path(ROOT) / "game" / "contracts" / "game_contract_v0.json"
    if not game_contract.exists():
        print(f"FAIL: missing game contract: {game_contract}", file=sys.stderr)
        return 2

    try:
        init_workdir(str(wd), seed=int(args.seed), season_length_ticks=int(args.season_length_ticks))

        # Enable dungeon runs for the demo gear loop (fail-closed default is OFF).
        if bool(args.include_gear_loop):
            _enable_dungeon_runs(wd)

        # 1) REGISTER -> spawns first village
        write_command(
            str(wd),
            str(args.player_id),
            "REGISTER",
            {"nickname": str(args.nickname), "village_name": str(args.village_name), "x": int(args.x), "y": int(args.y)},
            client_request_id="demo_reg_1",
        )
        run(str(wd), contract_path=str(game_contract), ticks=int(args.ticks_after_register))

        vid = _find_player_village_id(wd, str(args.player_id))

        # 1b) HERO_CREATE (idempotent)
        write_command(
            str(wd),
            str(args.player_id),
            "HERO_CREATE",
            {},
            client_request_id="demo_hero_create_1",
        )
        run(str(wd), contract_path=str(game_contract), ticks=1)

        # 1c) Gear-loop onboarding probe: attempt shard recipe craft with 0 shards.
        # Purpose: emit a deterministic COMMAND_REJECTED with human_hint.
        # This is a hard-gated UX invariant: new player must see "why" before success.
        if bool(args.include_gear_loop):
            hero_id = _find_player_hero_id(wd, str(args.player_id))
            write_command(
                str(wd),
                str(args.player_id),
                "CRAFT_HERO_GEAR_FROM_SHARDS",
                {"hero_id": str(hero_id), "rarity": "uncommon"},
                client_request_id="demo_craft_probe_0",
            )
            run(str(wd), contract_path=str(game_contract), ticks=1)

        # 2) BUILD farm + TRAIN troops
        write_command(
            str(wd),
            str(args.player_id),
            "VILLAGE_BUILD_START",
            {"village_id": str(vid), "building": "farm"},
            client_request_id="demo_build_farm_1",
        )
        write_command(
            str(wd),
            str(args.player_id),
            "TRAIN",
            {"village_id": str(vid), "unit": str(args.train_unit), "count": int(args.train_count)},
            client_request_id="demo_train_1",
        )
        run(str(wd), contract_path=str(game_contract), ticks=int(args.ticks_after_build_train))

        # 3) ATTACK default NPC seed village
        write_command(
            str(wd),
            str(args.player_id),
            "ATTACK",
            {"from_village_id": str(vid), "to_village_id": "npc_village_0", "troops": {str(args.train_unit): int(args.train_count)}},
            client_request_id="demo_attack_npc_1",
        )
        run(str(wd), contract_path=str(game_contract), ticks=int(args.ticks_after_attack))

        # 4) Optional: gear loop (dungeon -> salvage -> craft)
        if bool(args.include_gear_loop):
            # Deterministically prep enough troops for PvE raid checks.
            _top_up_demo_troops(wd, village_id=str(vid), militia=2500, archer=2500)

            # Find dungeon POIs deterministically from world seed.
            world_seed = str(args.seed)
            dungeons = _find_dungeon_pois(world_seed=world_seed, limit=60)
            if not dungeons:
                raise RuntimeError("demo_missing_dungeon_poi")

            hero_id = _find_player_hero_id(wd, str(args.player_id))
            law = gear_law_mod.load_gear_law_contract(repo_root=Path(ROOT))

            # Collect shards by clearing a few dungeons and salvaging dungeon_clear drops.
            # Target: craft at least one item via shards.
            crafted = False
            # Needs enough dungeon-clear drops to meet shards_required (default uncommon_shard: 10).
            # Keep this high but finite; loop remains deterministic.
            max_raids = 600
            raid_i = 0
            seen_item_ids: set[str] = set()
            for (dx, dy) in dungeons:
                # Raid until CLEARED (max 6 attempts per dungeon to be safe).
                for _j in range(6):
                    raid_i += 1
                    if raid_i > max_raids:
                        break
                    write_command(
                        str(wd),
                        str(args.player_id),
                        "DUNGEON_RAID",
                        {"x": int(dx), "y": int(dy), "troops": {"militia": 1000, "archer": 1000}, "choice": "hold", "from_village_id": str(vid)},
                        client_request_id=f"demo_raid_{raid_i}",
                    )
                    run(str(wd), contract_path=str(game_contract), ticks=1)
                    # Keep raid inputs stable by restoring troop stock.
                    _top_up_demo_troops(wd, village_id=str(vid), militia=2500, archer=2500)

                    # If we got a dungeon_clear drop, salvage it.
                    drops = _any_equipment_items(wd, kind="dungeon_clear")
                    before_drop_count = len(seen_item_ids)
                    for it in drops:
                        item_id = str(it.get("item_id") or it.get("id") or "").strip()
                        rarity = str(it.get("rarity") or "").strip()
                        if not item_id or not rarity:
                            continue
                        if item_id in seen_item_ids:
                            continue
                        seen_item_ids.add(item_id)
                        write_command(
                            str(wd),
                            str(args.player_id),
                            "SALVAGE_ITEM",
                            {"hero_id": str(hero_id), "item_id": str(item_id)},
                            client_request_id=f"demo_salv_{raid_i}_{item_id}",
                        )
                        run(str(wd), contract_path=str(game_contract), ticks=1)

                    new_drop_observed = len(seen_item_ids) > before_drop_count

                    # Try craft if any token meets required count.
                    hdoc = _read_json(wd / "heroes.json")
                    hitems = hdoc.get("items") if isinstance(hdoc, dict) else None
                    hero = None
                    if isinstance(hitems, list):
                        for it in hitems:
                            if isinstance(it, dict) and str(it.get("hero_id") or "") == str(hero_id):
                                hero = it
                                break
                    rsh = hero.get("rarity_shards") if isinstance(hero, dict) and isinstance(hero.get("rarity_shards"), dict) else {}
                    for r in ["uncommon", "rare", "epic", "legendary", "mythic"]:
                        tok = _rarity_to_token(rarity=r, law=law)
                        if not tok:
                            continue
                        have = int(rsh.get(tok) or 0)
                        need = int(gear_law_mod.hero_shard_recipe_required(law=law, token=tok) or 0)
                        if need > 0 and have >= need:
                            write_command(
                                str(wd),
                                str(args.player_id),
                                "CRAFT_HERO_GEAR_FROM_SHARDS",
                                {"hero_id": str(hero_id), "rarity": str(r)},
                                client_request_id=f"demo_craft_{r}_{raid_i}",
                            )
                            run(str(wd), contract_path=str(game_contract), ticks=1)
                            crafted = True
                            break
                    if crafted:
                        break

                    # Move to the next dungeon once we got a clear drop from this one.
                    if new_drop_observed:
                        break
                if crafted:
                    break

            if not crafted:
                raise RuntimeError("demo_failed_to_craft_from_shards")

    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print(f"FAIL: {e}", file=sys.stderr)
        return 4

    print("OK", str(wd))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
