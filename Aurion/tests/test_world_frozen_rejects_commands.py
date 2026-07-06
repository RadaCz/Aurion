import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.http_client import http_json as http_json_req


def _read_jsonl(path: Path):
    out = []
    if not path.exists():
        return out
    for ln in path.read_text("utf-8").splitlines():
        if ln.strip():
            out.append(json.loads(ln))
    return out


def test_world_frozen_rejects_attack(tmp_path, http_host, start_game_api_server):
    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    # Register two players so villages exist.
    httpd, port = start_game_api_server(str(wd))
    try:
        st, obj, _hdrs = http_json_req(
            http_host,
            port,
            "POST",
            "/api/game/command",
            body={"player_id": "alice", "type": "REGISTER", "payload": {"nickname": "Alice", "village_name": "A", "x": 0, "y": 0}, "client_request_id": "reg1"},
        )
        assert st == 200 and obj.get("status") == "ok"
        st, obj, _hdrs = http_json_req(
            http_host,
            port,
            "POST",
            "/api/game/command",
            body={"player_id": "bob", "type": "REGISTER", "payload": {"nickname": "Bob", "village_name": "B", "x": 1, "y": 0}, "client_request_id": "reg2"},
        )
        assert st == 200 and obj.get("status") == "ok"
    finally:
        httpd.shutdown()
        httpd.server_close()

    run_tick(str(wd), contract_path=contract)

    # find village ids
    vdoc = json.loads((wd / "villages.json").read_text("utf-8"))
    src = dst = None
    for vid, vv in (vdoc.get("villages") or {}).items():
        if not isinstance(vv, dict):
            continue
        if str(vv.get("owner_id") or "") == "alice":
            src = str(vid)
        if str(vv.get("owner_id") or "") == "bob":
            dst = str(vid)
    assert src and dst

    # Freeze world (ops outcome)
    w = json.loads((wd / "world.json").read_text("utf-8"))
    w["frozen"] = True
    w["freeze_reason"] = "season_end"
    w["freeze_tick"] = int(w.get("tick") or 0)
    (wd / "world.json").write_text(json.dumps(w, indent=2, sort_keys=True), encoding="utf-8")

    # Disable newbie PvP protection so the command can be enqueued.
    # We want to test WORLD_FROZEN rejection at apply-time (tick), not API guard.
    pdoc = json.loads((wd / "players.json").read_text("utf-8"))
    pm = pdoc.get("players") or {}
    for pid in ("alice", "bob"):
        rec = pm.get(pid)
        if isinstance(rec, dict):
            rec["protection_until_tick"] = 0
    (wd / "players.json").write_text(json.dumps(pdoc, indent=2, sort_keys=True), encoding="utf-8")

    # Enqueue an ATTACK (must be rejected at apply)
    httpd2, port2 = start_game_api_server(str(wd))
    try:
        st, obj, _hdrs = http_json_req(
            http_host,
            port2,
            "POST",
            "/api/game/command",
            body={"player_id": "alice", "type": "ATTACK", "payload": {"from_village_id": src, "to_village_id": dst, "troops": {"militia": 1}, "tactic": "raid"}, "client_request_id": "atk1"},
        )
        assert st == 200 and obj.get("status") == "ok"
    finally:
        httpd2.shutdown()
        httpd2.server_close()

    run_tick(str(wd), contract_path=contract)

    evs = _read_jsonl(wd / "events.jsonl")
    rej = [e for e in evs if e.get("type") == "COMMAND_REJECTED" and (e.get("payload") or {}).get("reason") == "WORLD_FROZEN"]
    assert rej, "expected WORLD_FROZEN rejection"
