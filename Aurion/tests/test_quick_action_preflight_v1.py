"""Fail-closed preflight for quick actions (v709 runtime-audit P0).

Runtime audit on v708 proved the worst button lie in the game: quick/train,
quick/scout and quick/raid answered HTTP 200 for commands the very next tick
rejected (barracks_required / food_deficit / no_scouts / not_enough_troops).
The player saw click -> success -> a silent rejection in the feed one tick later.

New contract: when the CURRENT village state already fails the tick rule, the
quick route answers 400 immediately with the SAME reason code the tick would
emit, and the command is NOT queued. The tick_runner rules stay the authority —
preflight mirrors them (clients/game_api/quick_preflight.py), it never invents
stricter rules (militia still trains without barracks; a fresh village with no
upkeep still trains at food 0, exactly like the tick).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

pytestmark = [pytest.mark.product, pytest.mark.api, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def game(tmp_path, monkeypatch):
    """Fresh world + registered player1 village at (5,5) + running API server."""
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "1")
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    (wd / "contract.json").write_text('{"schema":"contract_v0","world_seed":"1"}', encoding="utf-8")
    write_command(str(wd), player_id="player1", command_type="REGISTER",
                  payload={"nickname": "T", "village_name": "V", "x": 5, "y": 5},
                  client_request_id="reg")
    write_command(str(wd), player_id="player2", command_type="REGISTER",
                  payload={"nickname": "U", "village_name": "W", "x": 6, "y": 5},
                  client_request_id="reg2")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        yield wd, port


def _post(port, path, body, rid):
    return http_json("127.0.0.1", port, "POST", path,
                     body={**body, "player_id": "player1", "client_request_id": rid})


def _village_of(wd: Path, player_id: str):
    doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    for vid, v in doc["villages"].items():
        if isinstance(v, dict) and v.get("owner_id") == player_id:
            return doc, vid, v
    raise AssertionError(f"no village owned by {player_id}")


def _patch_village(wd: Path, player_id: str, **fields):
    doc, vid, v = _village_of(wd, player_id)
    for key, val in fields.items():
        cur = v.get(key) if isinstance(v.get(key), dict) else {}
        cur.update(val)
        v[key] = cur
    (wd / "villages.json").write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")
    return vid


def _queued_types(wd: Path):
    p = wd / "commands.jsonl"
    if not p.exists():
        return []
    return [json.loads(line).get("type") for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_scout_without_scouts_is_immediate_400_not_queued(game):
    wd, port = game
    st, data, _ = _post(port, "/api/game/quick/scout", {"x": 6, "y": 5}, "pf_scout_none")
    assert st == 400, f"scout with 0 scouts must fail closed at the route, got {st}: {data}"
    assert data.get("error") == "no_scouts"
    assert "SCOUT_SEND" not in _queued_types(wd), "rejected scout must not be queued"


def test_scout_with_scouts_is_accepted(game):
    wd, port = game
    _patch_village(wd, "player1", troops={"scout": 2})
    st, data, _ = _post(port, "/api/game/quick/scout", {"x": 6, "y": 5}, "pf_scout_ok")
    assert st == 200, f"scout with scouts at home must pass preflight, got {st}: {data}"


def test_train_archer_without_barracks_is_immediate_400(game):
    wd, port = game
    st, data, _ = _post(port, "/api/game/quick/train?unit=archer&n=1", {}, "pf_train_arch")
    assert st == 400, f"archer without barracks must fail closed at the route, got {st}: {data}"
    assert data.get("error") == "barracks_required"
    assert "TRAIN" not in _queued_types(wd), "rejected train must not be queued"


def test_train_in_food_deficit_is_immediate_400(game):
    wd, port = game
    _patch_village(wd, "player1", troops={"militia": 5}, resources={"food": 0})
    st, data, _ = _post(port, "/api/game/quick/train?unit=militia&n=1", {}, "pf_train_food")
    assert st == 400, f"train in food deficit must fail closed at the route, got {st}: {data}"
    assert data.get("error") == "food_deficit"


def test_train_militia_fresh_village_still_accepted(game):
    # Engine rule (tick_runner KROK 46): militia needs NO barracks, and the
    # food-deficit guard only bites when existing upkeep > 0. Preflight must
    # not be stricter than the tick.
    wd, port = game
    st, data, _ = _post(port, "/api/game/quick/train?unit=militia&n=2", {}, "pf_train_ok")
    assert st == 200, f"fresh-village militia train must stay accepted, got {st}: {data}"


def test_raid_with_empty_garrison_is_immediate_400(game):
    wd, port = game
    st, data, _ = _post(port, "/api/game/quick/raid", {"x": 6, "y": 5}, "pf_raid_none")
    assert st == 400, f"raid with an empty garrison must fail closed at the route, got {st}: {data}"
    assert data.get("error") == "no_troops"
    assert "ATTACK" not in _queued_types(wd), "rejected raid must not be queued"


def test_raid_with_garrison_is_accepted(game):
    wd, port = game
    _patch_village(wd, "player1", troops={"militia": 3})
    st, data, _ = _post(port, "/api/game/quick/raid", {"x": 6, "y": 5, "militia": 3}, "pf_raid_ok")
    assert st == 200, f"raid with a garrison must pass preflight, got {st}: {data}"


def _post_as(port, player_id, path, body, rid):
    return http_json("127.0.0.1", port, "POST", path,
                     body={**body, "player_id": player_id, "client_request_id": rid})


def test_scout_without_village_is_immediate_400(game):
    # Preflight v2: a player with NO owned village must fail closed at the
    # route (tick reason: no_village), never queue-then-reject.
    wd, port = game
    st, data, _ = _post_as(port, "ghost_1", "/api/game/quick/scout", {"x": 6, "y": 5}, "pf_nv_scout")
    assert st == 400, f"scout without a village must fail closed, got {st}: {data}"
    assert data.get("error") == "no_village"
    assert "SCOUT_SEND" not in _queued_types(wd)
    assert data.get("last_action_report_written") is True


def test_train_without_village_is_immediate_400_with_report(game):
    wd, port = game
    st, data, _ = _post_as(port, "ghost_2", "/api/game/quick/train?unit=militia&n=1", {}, "pf_nv_train")
    assert st == 400, f"train without a village must fail closed, got {st}: {data}"
    assert data.get("error") == "missing_village"
    assert "TRAIN" not in [t for t in _queued_types(wd)]
    assert data.get("last_action_report_written") is True, "missing_village must stay observable in Reports"


def test_raid_without_village_is_immediate_400_with_report(game):
    wd, port = game
    # target exists (player2's village at 6,5) but the attacker owns nothing
    st, data, _ = _post_as(port, "ghost_3", "/api/game/quick/raid", {"x": 6, "y": 5}, "pf_nv_raid")
    assert st == 400, f"raid without a village must fail closed, got {st}: {data}"
    assert data.get("error") == "missing_player_village"
    assert data.get("last_action_report_written") is True


def test_player_flow_without_village_offers_no_combat_actions(game):
    # Acceptance: has_village=false -> no enabled scout/raid/train in the flow.
    from game.mvp.status_cli import read_status_summary
    wd, _port = game
    st = read_status_summary(str(wd), player_id="ghost_4")
    pf = st.get("player_flow") or {}
    assert pf.get("has_village") is False
    for a in (pf.get("available_actions") or []):
        aid = str(a.get("id") or "")
        api = str(a.get("api") or "")
        if a.get("enabled") is False:
            continue
        assert "scout" not in aid and "raid" not in aid and "train" not in aid, \
            f"no-village flow must not offer combat action {aid}"
        assert "/quick/scout" not in api and "/quick/raid" not in api and "/quick/train" not in api


def test_rejected_preflight_writes_last_action_report(game):
    # A fail-closed 400 must stay observable in the Reports feed, exactly like
    # WriterError rejections (same route branch).
    wd, port = game
    st, data, _ = _post(port, "/api/game/quick/scout", {"x": 6, "y": 5}, "pf_scout_lar")
    assert st == 400
    assert data.get("last_action_report_written") is True
    reports = sorted((wd / "reports").glob("last_action_*.json"))
    assert reports, "preflight rejection must write a last_action_report"
    doc = json.loads(reports[-1].read_text(encoding="utf-8"))
    assert doc.get("reason_code") == "no_scouts"
