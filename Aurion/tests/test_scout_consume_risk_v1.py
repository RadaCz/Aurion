"""SCOUT_SEND spends and risks real scouts (slice 2, integration).

Failing-first against the tick flow: without scouts -> reject no_scouts; with
scouts -> consume on send, survivors return on arrival, exactly-once on both
sides; against a defended target the risk is real and all-dead yields no intel.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _setup(tmp_path, scouts: int, *, seed: int = 1):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=seed, season_length_ticks=30)
    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")
    write_command(str(wd), "tg_1", "REGISTER",
                  {"nickname": "A", "village_name": "V", "x": 1, "y": 1}, client_request_id="reg")
    run_tick(str(wd), contract_path=str(contract))
    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vid = vx = vy = None
    for v_id, v in (villages.get("villages") or {}).items():
        if v.get("owner_id") == "tg_1":
            vid, vx, vy = v_id, int(v["x"]), int(v["y"])
            v.setdefault("troops", {})["scout"] = int(scouts)
            break
    (wd / "villages.json").write_text(json.dumps(villages), encoding="utf-8")
    return wd, contract, vid, vx, vy


def _scout_count(wd, vid) -> int:
    villages = json.loads((Path(wd) / "villages.json").read_text(encoding="utf-8"))
    return int(((villages["villages"][vid].get("troops") or {}).get("scout") or 0))


def _inject_village(wd, vid, x, y, troops):
    villages = json.loads((Path(wd) / "villages.json").read_text(encoding="utf-8"))
    villages["villages"][vid] = {"owner_id": "rival_1", "x": int(x), "y": int(y), "troops": dict(troops)}
    (Path(wd) / "villages.json").write_text(json.dumps(villages), encoding="utf-8")


def _read_scout_report(wd):
    rdir = Path(wd) / "reports"
    files = sorted(rdir.glob("scout_*.json")) if rdir.exists() else []
    if not files:
        return None
    return json.loads(files[-1].read_text(encoding="utf-8")).get("payload") or {}


def _tick(wd, contract, n=1):
    for _ in range(n):
        run_tick(str(wd), contract_path=str(contract))


def test_send_without_scouts_is_rejected(tmp_path):
    wd, contract, vid, vx, vy = _setup(tmp_path, 0)
    write_command(str(wd), "tg_1", "SCOUT_SEND", {"to_x": 5, "to_y": 5, "count": 3}, client_request_id="sc")
    _tick(wd, contract)
    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    assert not (world.get("scout_jobs") or {}), "no scout job may be created without scouts"
    assert _scout_count(wd, vid) == 0


def test_send_consumes_scouts(tmp_path):
    wd, contract, vid, vx, vy = _setup(tmp_path, 5)
    write_command(str(wd), "tg_1", "SCOUT_SEND", {"to_x": 5, "to_y": 5, "count": 3}, client_request_id="sc")
    _tick(wd, contract)
    assert _scout_count(wd, vid) == 2, "3 of 5 scouts consumed on send"


def test_count_clamped_to_available(tmp_path):
    wd, contract, vid, vx, vy = _setup(tmp_path, 2)
    write_command(str(wd), "tg_1", "SCOUT_SEND", {"to_x": 5, "to_y": 5, "count": 5}, client_request_id="sc")
    _tick(wd, contract)
    assert _scout_count(wd, vid) == 0, "cannot send more scouts than are home"


def test_survivors_return_exactly_once(tmp_path):
    wd, contract, vid, vx, vy = _setup(tmp_path, 3)
    write_command(str(wd), "tg_1", "SCOUT_SEND", {"to_x": 5, "to_y": 5, "count": 3}, client_request_id="sc")
    _tick(wd, contract)          # consume
    assert _scout_count(wd, vid) == 0
    _tick(wd, contract, 6)       # travel + resolve
    rep = _read_scout_report(wd)
    assert rep is not None, "a scout report must be produced when scouts survive"
    survivors = int(rep.get("survivors"))
    lost = int(rep.get("lost"))
    assert survivors + lost == 3, "sent count conserved"
    assert _scout_count(wd, vid) == survivors, "exactly the survivors came home"
    home_after_once = _scout_count(wd, vid)
    _tick(wd, contract, 3)       # further ticks must not re-credit
    assert _scout_count(wd, vid) == home_after_once, "return is exactly-once"


def test_duplicate_command_consumes_once(tmp_path):
    wd, contract, vid, vx, vy = _setup(tmp_path, 5)
    write_command(str(wd), "tg_1", "SCOUT_SEND", {"to_x": 5, "to_y": 5, "count": 3}, client_request_id="dup")
    _tick(wd, contract)
    assert _scout_count(wd, vid) == 2
    # same client_request_id again -> job_exists noop, no second consume
    write_command(str(wd), "tg_1", "SCOUT_SEND", {"to_x": 5, "to_y": 5, "count": 3}, client_request_id="dup")
    _tick(wd, contract)
    assert _scout_count(wd, vid) == 2, "duplicate SCOUT_SEND must not consume twice"


def test_defended_target_risk_gate(tmp_path):
    # A strongly defended target: the report carries a real risk band, and the
    # intel gate holds — no_intel iff every scout died, troops home == survivors.
    wd, contract, vid, vx, vy = _setup(tmp_path, 5)
    _inject_village(wd, "rival_v", 3, 3, {"militia": 50})
    write_command(str(wd), "tg_1", "SCOUT_SEND", {"to_x": 3, "to_y": 3, "count": 5}, client_request_id="sc")
    _tick(wd, contract)
    assert _scout_count(wd, vid) == 0
    _tick(wd, contract, 6)
    rep = _read_scout_report(wd)
    assert rep is not None
    assert rep.get("risk_band") == "strong", "50 militia -> strong band"
    assert rep.get("loss_pct") == 40
    survivors = int(rep.get("survivors"))
    has_no_intel = bool(rep.get("no_intel"))
    assert has_no_intel == (survivors <= 0), "no_intel iff all scouts died"
    assert _scout_count(wd, vid) == survivors
