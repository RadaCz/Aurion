from __future__ import annotations

import json
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_hero(workdir: Path, player_id: str = "p1") -> dict:
    hd = json.loads((workdir / "heroes.json").read_text(encoding="utf-8"))
    for it in hd.get("items") or []:
        if isinstance(it, dict) and str(it.get("hero_id") or "") == f"hero_{player_id}":
            return it
    raise AssertionError("hero not found")


def _count_inventory(hero: dict, itype: str, key: str) -> int:
    inv = hero.get("inventory") if isinstance(hero.get("inventory"), list) else []
    total = 0
    for e in inv:
        if not isinstance(e, dict):
            continue
        if str(e.get("type") or "") != itype:
            continue
        if str(e.get("key") or "") != key:
            continue
        try:
            total += int(e.get("qty") or 0)
        except (ValueError, TypeError):
            total += 0
    return int(total)


def test_alchemy_combine_tx_idempotent(tmp_path: Path) -> None:
    workdir = tmp_path / "w"
    init_workdir(workdir=str(workdir), seed=777)
    contract = workdir / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    write_command(workdir=str(workdir), player_id="p1", command_type="FOUND_VILLAGE", payload={}, client_request_id="tx_found")
    write_command(workdir=str(workdir), player_id="p1", command_type="HERO_CREATE", payload={"class": "warrior"}, client_request_id="tx_hero")
    run_tick(str(workdir), contract_path=str(contract))
    run_tick(str(workdir), contract_path=str(contract))

    # Inject salvage inputs.
    hd = json.loads((workdir / "heroes.json").read_text(encoding="utf-8"))
    for it in hd.get("items") or []:
        if isinstance(it, dict) and str(it.get("hero_id") or "") == "hero_p1":
            inv = it.get("inventory") if isinstance(it.get("inventory"), list) else []
            inv.append({"item_id": "s1", "type": "salvage", "key": "cracked_gem_dust", "qty": 3})
            inv.append({"item_id": "s2", "type": "salvage", "key": "old_leather_scrap", "qty": 2})
            it["inventory"] = inv
    (workdir / "heroes.json").write_text(canonical_dumps(hd) + "\n", encoding="utf-8")

    hero0 = _load_hero(workdir)
    assert _count_inventory(hero0, "salvage", "cracked_gem_dust") >= 3

    # Combine (tx-idempotent).
    write_command(
        workdir=str(workdir),
        player_id="p1",
        command_type="ALCHEMY_COMBINE",
        payload={"hero_id": "hero_p1", "recipe_key": "alch_fortify_scroll", "inputs": {"cracked_gem_dust": 3, "old_leather_scrap": 2}},
        client_request_id="tx_alchemy",
    )
    run_tick(str(workdir), contract_path=str(contract))

    h1 = _load_hero(workdir)
    scrolls_1 = _count_inventory(h1, "scroll", "scroll_fortify")
    assert scrolls_1 == 1
    assert "tx_alchemy" in (h1.get("alchemy_tx") or {})

    # Repeat with same tx_id: must dedupe and not mint another scroll.
    write_command(
        workdir=str(workdir),
        player_id="p1",
        command_type="ALCHEMY_COMBINE",
        payload={"hero_id": "hero_p1", "recipe_key": "alch_fortify_scroll", "inputs": {"cracked_gem_dust": 3, "old_leather_scrap": 2}},
        client_request_id="tx_alchemy",
    )
    run_tick(str(workdir), contract_path=str(contract))
    h2 = _load_hero(workdir)
    assert _count_inventory(h2, "scroll", "scroll_fortify") == 1
