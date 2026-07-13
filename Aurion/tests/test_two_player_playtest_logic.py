"""KROK 38: Test two-player playtest logic (HTTP flow, no UI).

Verifies that playtest endpoints generate report+replay correctly.
"""
import json
from pathlib import Path

import pytest

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import run_tick


@pytest.fixture
def workdir(tmp_path):
    """Deterministic workdir for test."""
    wd = tmp_path / "test_playtest"
    wd.mkdir(parents=True, exist_ok=True)
    return wd


def test_two_player_playtest_generates_report_and_replay(workdir):
    """KROK 38: Verify playtest flow generates battle report with replay."""
    from game.mvp.alliances import create_alliance, join_alliance
    from game.mvp.market import create_offer, accept_offer
    from game.client_writer import write_command
    from game.mvp.tick_runner import init_workdir
    
    contract_path = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"
    
    # Initialize workdir properly
    init_workdir(str(workdir), seed=42, season_length_ticks=1000)
    world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    tick = int(world.get("tick") or 0)
    
    p1 = "playtest_p1"
    p2 = "playtest_p2"
    
    # Step 1: Register p1 and p2
    write_command(str(workdir), p1, "REGISTER", {"nickname": "Player1", "x": 0, "y": 0, "village_name": "P1 Village"}, client_request_id=f"test_reg1_{tick}", tick=tick)
    write_command(str(workdir), p2, "REGISTER", {"nickname": "Player2", "x": 1, "y": 1, "village_name": "P2 Village"}, client_request_id=f"test_reg2_{tick}", tick=tick)
    run_tick(str(workdir), contract_path=str(contract_path))
    
    # Get village IDs
    villages_path = workdir / "villages.json"
    villages_doc = json.loads(villages_path.read_text(encoding="utf-8"))
    villages = villages_doc.get("villages", {})
    p1_vid = None
    p2_vid = None
    for vid, vv in villages.items():
        if isinstance(vv, dict):
            owner = str(vv.get("owner_id", ""))
            if owner == p1 and not p1_vid:
                p1_vid = vid
            if owner == p2 and not p2_vid:
                p2_vid = vid
    
    assert p1_vid, "p1 village not found"
    assert p2_vid, "p2 village not found"
    
    # Step 2: p1 creates alliance
    create_alliance(str(workdir), player_id=p1, tag="TEST", name="Test Alliance")
    
    # Step 3: p2 joins alliance
    join_alliance(str(workdir), player_id=p2, tag="TEST")
    
    # Step 4: Give resources to players for market
    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    v1 = (villages.get("villages") or {}).get(p1_vid)
    v2 = (villages.get("villages") or {}).get(p2_vid)
    if isinstance(v1, dict):
        res = v1.get("resources") or {}
        res["wood"] = 100
        v1["resources"] = res
        v1.setdefault("buildings", {})["market"] = 1
        villages["villages"][p1_vid] = v1
    if isinstance(v2, dict):
        res = v2.get("resources") or {}
        res["clay"] = 100
        v2["resources"] = res
        v2.setdefault("buildings", {})["market"] = 1
        villages["villages"][p2_vid] = v2
    (workdir / "villages.json").write_text(json.dumps(villages, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    # Step 5: p1 creates market offer
    create_result = create_offer(str(workdir), player_id=p1, give={"wood": 100}, get={"clay": 100})
    offer_id = create_result.get("offer_id")
    assert offer_id, "offer_id not returned"
    
    # Step 6: p2 accepts offer
    accept_result = accept_offer(str(workdir), player_id=p2, offer_id=offer_id)
    assert accept_result.get("ok"), "accept_offer failed"
    
    # Step 7: Train troops for p1 (give resources first)
    # 2026-07-13 Round 3 friction rebase: militia now costs 2/2/1/1 per unit
    # (was 0/0/0/0). For 5 militia: 10 wood, 10 clay, 5 iron, 5 food. Top up
    # all four instead of just food. See DECISIONS.md 'Unit-cost friction'.
    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    v1 = (villages.get("villages") or {}).get(p1_vid)
    if isinstance(v1, dict):
        res = v1.get("resources") or {}
        res["wood"] = max(int(res.get("wood") or 0), 100)
        res["clay"] = max(int(res.get("clay") or 0), 100)
        res["iron"] = max(int(res.get("iron") or 0), 50)
        res["food"] = max(int(res.get("food") or 0), 100)
        v1["resources"] = res
        villages["villages"][p1_vid] = v1
        (workdir / "villages.json").write_text(json.dumps(villages, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    tick = int(world.get("tick") or 0)
    write_result = write_command(str(workdir), p1, "TRAIN", {"village_id": p1_vid, "unit": "militia", "count": 5}, client_request_id=f"test_train_{tick}", tick=tick)
    assert write_result.get("status") == "ok", f"TRAIN command write failed: {write_result}"
    run_tick(str(workdir), contract_path=str(contract_path))
    # Run more ticks to complete training
    for i in range(3):
        run_tick(str(workdir), contract_path=str(contract_path))
    
    # Step 8: Verify p1 has troops
    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    v1 = (villages.get("villages") or {}).get(p1_vid)
    troops = (v1.get("troops") or {}) if isinstance(v1, dict) else {}
    militia_count = int(troops.get("militia") or 0)
    assert militia_count >= 3, f"p1 has only {militia_count} militia, need 3"
    
    # Step 9: p1 attacks p2
    world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    tick = int(world.get("tick") or 0)
    write_result = write_command(str(workdir), p1, "ATTACK", {
        "from_village_id": p1_vid,
        "to_village_id": p2_vid,
        "troops": {"militia": 3}
    }, client_request_id=f"test_attack_{tick}", tick=tick)
    assert write_result.get("status") == "ok", f"ATTACK command write failed: {write_result}"
    
    # Run multiple ticks to allow travel and battle resolution
    for i in range(8):
        run_tick(str(workdir), contract_path=str(contract_path))
    
    # KROK 38: Verify battle report exists
    reports_dir = workdir / "reports"
    if not reports_dir.exists():
        reports_dir.mkdir(parents=True, exist_ok=True)
    
    # Check for battle events in events.jsonl
    events_path = workdir / "events.jsonl"
    battle_events = []
    if events_path.exists():
        for line in events_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
                if isinstance(ev, dict) and ev.get("type") in ("BATTLE_STARTED", "BATTLE_RESOLVED"):
                    battle_events.append(ev)
            except (json.JSONDecodeError, ValueError):
                continue
    
    battle_reports = list(reports_dir.glob("battle_*.json")) if reports_dir.exists() else []
    
    # If no reports yet, check if battle event exists (may need more ticks)
    if len(battle_reports) == 0 and len(battle_events) == 0:
        # Try a few more ticks
        for i in range(3):
            run_tick(str(workdir), contract_path=str(contract_path))
        battle_reports = list(reports_dir.glob("battle_*.json")) if reports_dir.exists() else []
    
    assert len(battle_reports) > 0, f"No battle report found (reports_dir exists: {reports_dir.exists()}, battle_events: {len(battle_events)})"
    
    latest_report = battle_reports[-1]
    report_data = json.loads(latest_report.read_text(encoding="utf-8"))
    
    assert report_data.get("schema") == "battle_report_v1", "Invalid report schema"
    assert report_data.get("from") == p1_vid, "Report from village mismatch"
    assert report_data.get("to") == p2_vid, "Report to village mismatch"
    
    # KROK 38: Verify replay_ref.path exists
    replay_ref = report_data.get("replay_ref")
    assert replay_ref, "replay_ref missing in report"
    assert replay_ref.get("path"), "replay_ref.path missing"
    
    replay_path = workdir / replay_ref["path"]
    assert replay_path.exists(), f"Replay file not found: {replay_path}"
    
    # Verify replay has content
    replay_data = json.loads(replay_path.read_text(encoding="utf-8"))
    assert isinstance(replay_data, dict), "Replay is not a dict"
    assert "phases" in replay_data or "steps" in replay_data, "Replay missing phases/steps"
    
    print(f"[OK] Two-player playtest: report={latest_report.name}, replay={replay_path.name}")
