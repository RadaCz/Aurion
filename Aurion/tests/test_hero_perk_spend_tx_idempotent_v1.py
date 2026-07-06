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


def test_hero_perk_spend_tx_idempotent(tmp_path: Path) -> None:
    workdir = tmp_path / "w"
    init_workdir(workdir=str(workdir), seed=123)
    contract = workdir / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Ensure player exists via founding a village (common test harness pattern).
    write_command(workdir=str(workdir), player_id="p1", command_type="FOUND_VILLAGE", payload={}, client_request_id="tx_found")
    write_command(workdir=str(workdir), player_id="p1", command_type="HERO_CREATE", payload={"class": "warrior"}, client_request_id="tx_hero")
    run_tick(str(workdir), contract_path=str(contract))
    run_tick(str(workdir), contract_path=str(contract))

    # Give hero one perk point (level 2) deterministically (level = 1 + xp//100).
    hd = json.loads((workdir / "heroes.json").read_text(encoding="utf-8"))
    for it in hd.get("items") or []:
        if isinstance(it, dict) and str(it.get("hero_id") or "") == "hero_p1":
            it["xp"] = 100
            it["perk_points_spent"] = 0
    (workdir / "heroes.json").write_text(canonical_dumps(hd) + "\n", encoding="utf-8")

    # Let tick recompute derived hero fields from xp.
    run_tick(str(workdir), contract_path=str(contract))

    # Spend once.
    write_command(workdir=str(workdir), player_id="p1", command_type="HERO_PERK_SPEND", payload={"perk_key": "PERK_LOGISTICS_I"}, client_request_id="tx_perk")
    run_tick(str(workdir), contract_path=str(contract))

    h1 = _load_hero(workdir)
    assert "PERK_LOGISTICS_I" in (h1.get("perks_unlocked") or [])
    assert int(h1.get("perk_points") or 0) == 0
    assert "tx_perk" in (h1.get("perk_spend_tx") or {})

    # Spend again with the same tx id: must dedupe and not change points_spent.
    spent_before = int(h1.get("perk_points_spent") or 0)
    write_command(workdir=str(workdir), player_id="p1", command_type="HERO_PERK_SPEND", payload={"perk_key": "PERK_LOGISTICS_I"}, client_request_id="tx_perk")
    run_tick(str(workdir), contract_path=str(contract))
    h2 = _load_hero(workdir)
    assert int(h2.get("perk_points_spent") or 0) == spent_before
    assert "tx_perk" in (h2.get("perk_spend_tx") or {})
