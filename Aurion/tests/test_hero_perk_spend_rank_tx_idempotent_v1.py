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


def test_hero_perk_spend_rank_tx_idempotent(tmp_path: Path) -> None:
    workdir = tmp_path / "w"
    init_workdir(workdir=str(workdir), seed=123)
    contract = workdir / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Ensure player exists and has a hero.
    write_command(workdir=str(workdir), player_id="p1", command_type="FOUND_VILLAGE", payload={}, client_request_id="tx_found")
    write_command(workdir=str(workdir), player_id="p1", command_type="HERO_CREATE", payload={"class": "warrior"}, client_request_id="tx_hero")
    run_tick(str(workdir), contract_path=str(contract))
    run_tick(str(workdir), contract_path=str(contract))

    # Give hero one perk point by leveling to 2 deterministically.
    hd = json.loads((workdir / "heroes.json").read_text(encoding="utf-8"))
    for it in hd.get("items") or []:
        if isinstance(it, dict) and str(it.get("hero_id") or "") == "hero_p1":
            it["xp"] = 100
            it["perk_points_spent"] = 0
            it["perk_ranks"] = {}
    (workdir / "heroes.json").write_text(canonical_dumps(hd) + "\n", encoding="utf-8")
    run_tick(str(workdir), contract_path=str(contract))

    # Spend rank point once.
    write_command(
        workdir=str(workdir),
        player_id="p1",
        command_type="HERO_PERK_SPEND",
        payload={"perk_id": "PERK_LOGISTICS_I", "points": 1},
        client_request_id="tx_rank",
    )
    run_tick(str(workdir), contract_path=str(contract))

    h1 = _load_hero(workdir)
    ranks = h1.get("perk_ranks") if isinstance(h1.get("perk_ranks"), dict) else {}
    assert int(ranks.get("PERK_LOGISTICS_I") or 0) == 1
    assert int(h1.get("perk_points") or 0) == 0
    assert "tx_rank" in (h1.get("perk_spend_tx") or {})

    rep_name = "hero_perk_spent_tx_rank.json"
    assert (workdir / "reports" / rep_name).exists()

    # Spend again with same tx: must dedupe and keep rank/points.
    spent_before = int(h1.get("perk_points_spent") or 0)
    write_command(
        workdir=str(workdir),
        player_id="p1",
        command_type="HERO_PERK_SPEND",
        payload={"perk_id": "PERK_LOGISTICS_I", "points": 1},
        client_request_id="tx_rank",
    )
    run_tick(str(workdir), contract_path=str(contract))
    h2 = _load_hero(workdir)
    ranks2 = h2.get("perk_ranks") if isinstance(h2.get("perk_ranks"), dict) else {}
    assert int(ranks2.get("PERK_LOGISTICS_I") or 0) == 1
    assert int(h2.get("perk_points_spent") or 0) == spent_before
