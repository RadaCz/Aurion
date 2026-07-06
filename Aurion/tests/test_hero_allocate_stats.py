import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_hero_allocate_stats_spends_points_and_updates_squad_slots(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Create hero.
    write_command(str(wd), "alice", "HERO_CREATE", {"class": "warrior"}, client_request_id="hc_1")
    run_tick(str(wd), contract_path=str(contract))

    # Boost XP to level 11 (level is derived: 1 + xp//100).
    hp = wd / "heroes.json"
    hd = _load_json(hp)
    items = hd.get("items") or []
    for it in items:
        if isinstance(it, dict) and it.get("hero_id") == "hero_alice":
            it["xp"] = 1000
    hp.write_text(json.dumps(hd, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")

    # Run a tick so hero normalization recomputes level/points.
    run_tick(str(wd), contract_path=str(contract))

    # Allocate 3 points (2 per level => (11-1)*2=20 total points).
    write_command(
        str(wd),
        "alice",
        "HERO_ALLOCATE_STATS",
        {"hero_id": "hero_alice", "alloc": {"str": 2, "vit": 1}},
        client_request_id="ha_1",
    )
    run_tick(str(wd), contract_path=str(contract))

    hd2 = _load_json(hp)
    hero = None
    for it in (hd2.get("items") or []):
        if isinstance(it, dict) and it.get("hero_id") == "hero_alice":
            hero = it
            break
    assert hero is not None
    assert int(hero.get("level") or 0) == 11
    assert int(hero.get("squad_slots") or 0) == 3
    # Base stats for warrior are deterministic (str=2, dex=1, int=1, vit=1)
    stats = hero.get("stats") or {}
    assert int(stats.get("str") or 0) == 4
    assert int(stats.get("vit") or 0) == 2
    # Points bookkeeping must update.
    assert int(hero.get("stat_points_total") or 0) == 20
    assert int(hero.get("stat_points_spent") or 0) >= 3
    assert int(hero.get("stat_points_unspent") or 0) == 17
