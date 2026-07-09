"""Golden-loop contract regression: the player UI (aurion_web/play.html) must hit the
backend with the exact payload shapes the backend expects, and a bad player payload must
fail closed with 400 — never a 500.

Closes the runtime-proven P0 bugs:
- quick/scout read coords from the BODY; a missing body coord (int(None)) raised TypeError
  which the handler did NOT catch -> 500. Now caught -> 400 bad_coords.
- TRAVEL_START needs payload.{to_x,to_y}; flat top-level x/y -> 400 invalid_payload.
- quests/claim reads quest_id from the BODY; ?id= query param -> 400 missing_quest_id.
"""

from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

ROOT = Path(__file__).resolve().parents[1]
QUESTS_JS = ROOT / "aurion_web" / "js" / "quests.js"


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")  # localhost test: no session header needed
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "1")
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    (wd / "contract.json").write_text('{"schema":"contract_v0","world_seed":"1"}', encoding="utf-8")
    write_command(str(wd), player_id="player1", command_type="REGISTER",
                  payload={"nickname": "T", "village_name": "V", "x": 5, "y": 5},
                  client_request_id="reg")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    # v709 preflight contract: quick/scout fails closed (400 no_scouts) when no scout
    # is home — see tests/test_quick_action_preflight_v1.py. This file asserts the
    # coords-parsing contract (400 bad_coords, never 500), so give the player scouts.
    import json as _json
    vdoc = _json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    for v in vdoc.get("villages", {}).values():
        if isinstance(v, dict) and v.get("owner_id") == "player1":
            troops = v.get("troops") if isinstance(v.get("troops"), dict) else {}
            troops["scout"] = 2
            v["troops"] = troops
    (wd / "villages.json").write_text(_json.dumps(vdoc, sort_keys=True), encoding="utf-8")
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        yield port


def _post(port, path, body):
    return http_json("127.0.0.1", port, "POST", path,
                     body={**body, "player_id": "player1", "client_request_id": f"t_{abs(hash(path+str(body)))%99999}"})


def test_scout_bad_coords_is_400_not_500(server):
    # The exact play.html bug class: coords missing from the body -> int(None) -> must be 400.
    st, data, _ = _post(server, "/api/game/quick/scout", {})
    assert st == 400, f"missing coords must be 400 bad_coords, got {st}: {data}"
    assert isinstance(data, dict) and data.get("error") == "bad_coords"


def test_scout_body_coords_ok(server):
    st, data, _ = _post(server, "/api/game/quick/scout", {"x": 6, "y": 5})
    assert st == 200, f"scout with body coords should be accepted, got {st}: {data}"
    assert isinstance(data, dict) and data.get("status") == "ok"


def test_travel_canonical_payload_ok(server):
    st, data, _ = _post(server, "/api/game/command",
                        {"type": "TRAVEL_START", "payload": {"to_x": 6, "to_y": 5, "mode": "walk"}})
    assert st == 200, f"TRAVEL_START with payload.to_x/to_y should be accepted, got {st}: {data}"


def test_travel_flat_xy_is_rejected_400(server):
    # The old play.html bug: flat top-level x/y (no payload wrapper) -> backend ignores them -> 400.
    st, data, _ = _post(server, "/api/game/command", {"type": "TRAVEL_START", "x": 6, "y": 5})
    assert st == 400, f"flat x/y must be rejected (invalid_payload), got {st}: {data}"


def test_quests_js_claim_sends_quest_id_in_body():
    src = QUESTS_JS.read_text(encoding="utf-8")
    assert '"/api/game/quests/claim"' in src or "'/api/game/quests/claim'" in src
    assert "quest_id" in src, "claimQuest must send quest_id in POST body"
    assert "/api/game/quests/claim?id=" not in src, "quest_id must not be sent as ?id= query param"


def test_quest_claim_query_id_is_rejected_400(server):
    # The play.html Quests-tab bug: ?id=q1_foo with empty body -> missing_quest_id.
    st, data, _ = http_json(
        "127.0.0.1", server, "POST", "/api/game/quests/claim?id=q1_found_village",
        body={"player_id": "player1", "client_request_id": "t_claim_query_id"},
    )
    assert st == 400, f"query ?id= must not satisfy claim, got {st}: {data}"
    assert isinstance(data, dict) and data.get("error") == "missing_quest_id"


def test_quest_claim_body_quest_id_passes_validation(server):
    # Body quest_id is accepted by the handler (player1 bootstrap completes q1_found_village).
    st, data, _ = _post(server, "/api/game/quests/claim", {"quest_id": "q1_found_village"})
    assert st == 200, f"body quest_id must be accepted, got {st}: {data}"
    assert isinstance(data, dict) and data.get("ok") is True and data.get("quest_id") == "q1_found_village"
