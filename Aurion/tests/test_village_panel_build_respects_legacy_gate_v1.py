from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _read_events(wd: Path) -> list[dict]:
    p = wd / "events.jsonl"
    if not p.exists():
        return []
    out: list[dict] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        out.append(json.loads(line))
    return out




def _find_player_village_id(wd: Path, player_id: str) -> str:
    p = wd / "villages.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    vmap = doc.get("villages")
    assert isinstance(vmap, dict)
    for vid, v in vmap.items():
        if not isinstance(v, dict):
            continue
        if str(v.get("owner_id") or "") == str(player_id):
            return str(vid)
    raise AssertionError("player_village_not_found")


def _set_village_resources(wd: Path, village_id: str, amount: int) -> None:
    p = wd / "villages.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    vmap = doc.get("villages")
    assert isinstance(vmap, dict) and village_id in vmap
    v = vmap[village_id]
    assert isinstance(v, dict)
    res = v.get("resources")
    if not isinstance(res, dict):
        res = {}
        v["resources"] = res
    for k in ["wood", "clay", "iron", "food"]:
        res[k] = int(amount)
    p.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

def _get_build_cta(obj: dict) -> dict | None:
    vhint = obj.get("village_state_hint")
    if not isinstance(vhint, dict):
        return None
    panel = vhint.get("village_panel")
    if not isinstance(panel, dict):
        return None
    secs = panel.get("sections")
    if not isinstance(secs, list):
        return None
    for sec in secs:
        if not isinstance(sec, dict):
            continue
        if str(sec.get("kind") or "") != "build":
            continue
        opts = sec.get("options")
        if not isinstance(opts, list):
            continue
        for o in opts:
            if not isinstance(o, dict):
                continue
            if not bool(o.get("can_start")):
                continue
            cta = o.get("cta")
            if not isinstance(cta, dict):
                continue
            if str(cta.get("command_type") or "") != "VILLAGE_BUILD_START":
                continue
            payload = cta.get("payload")
            if not isinstance(payload, dict):
                continue
            return {"command_type": "VILLAGE_BUILD_START", "payload": payload}
    return None


def test_village_panel_build_respects_legacy_gate_v1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Workdir A: force disable (even though test suite enables allow env by default)
    wdA = tmp_path / "a"
    wdA.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wdA), seed=1, season_length_ticks=60)
    seed_demo(str(wdA))

    monkeypatch.setenv("AURION_DISABLE_LEGACY_BUILD", "1")
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "0")
    with start_game_api_server(workdir=str(wdA)) as (_httpd, port):
        st, obj, _hdrs = http_json("127.0.0.1", port, "GET", "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0")
        assert st == 200
        assert isinstance(obj, dict) and bool(obj.get("ok"))
        cta = _get_build_cta(obj)
        assert isinstance(cta, dict)

    # Workdir B: enabled
    wdB = tmp_path / "b"
    wdB.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wdB), seed=1, season_length_ticks=60)
    seed_demo(str(wdB))
    village_id = _find_player_village_id(wdB, "tg_1")
    _set_village_resources(wdB, village_id, 99999)

    monkeypatch.delenv("AURION_DISABLE_LEGACY_BUILD", raising=False)
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "1")

    with start_game_api_server(workdir=str(wdB)) as (_httpd2, port2):
        st2, obj2, _hdrs2 = http_json("127.0.0.1", port2, "GET", "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0")
        assert st2 == 200
        assert isinstance(obj2, dict) and bool(obj2.get("ok"))
        cta2 = _get_build_cta(obj2)
        assert isinstance(cta2, dict)
        payload = cta2.get("payload")
        assert isinstance(payload, dict)

    contract = wdB / "contract.json"
    contract.write_text("{}", encoding="utf-8")
    run_tick(str(wdB), contract_path=str(contract))

    tx = "tx_build_panel_1"
    write_command(str(wdB), "tg_1", "VILLAGE_BUILD_START", payload, tx)
    run_tick(str(wdB), contract_path=str(contract))
    ev = _read_events(wdB)
    assert any(isinstance(e, dict) and str(e.get("type") or "") == "BUILD_START" and isinstance(e.get("payload"), dict) and str(e["payload"].get("tx_id") or "") == tx for e in ev)
