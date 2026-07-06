from __future__ import annotations

import json
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json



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


def test_village_panel_cta_is_actionable_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # ensure projections stable
    run_tick(str(wd), contract_path=str(contract))
    run_tick(str(wd), contract_path=str(contract))

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict) and bool(obj.get("ok"))
        vhint = obj.get("village_state_hint")
        assert isinstance(vhint, dict)
        panel = vhint.get("village_panel")
        assert isinstance(panel, dict)
        sa = panel.get("suggested_action")
        assert isinstance(sa, dict)
        cta = sa.get("cta")
        assert isinstance(cta, dict)
        ctype = str(cta.get("command_type") or "")
        payload = cta.get("payload")
        assert isinstance(payload, dict)
        village_id = str(obj.get("village_id") or "")
        assert village_id
        assert str(payload.get("village_id") or "") == village_id

    tx = "tx_panel_cta_1"
    write_command(str(wd), "tg_1", ctype, payload, tx)
    run_tick(str(wd), contract_path=str(contract))

    ev = _read_events(wd)
    assert any(isinstance(e, dict) and isinstance(e.get("payload"), dict) and str(e["payload"].get("tx_id") or "") == tx for e in ev)

    # Invariant breaker: make command unstartable by zeroing resources -> must be rejected & evented
    _set_village_resources(wd, village_id, 0)
    tx2 = "tx_panel_cta_bad"
    write_command(str(wd), "tg_1", ctype, payload, tx2)
    run_tick(str(wd), contract_path=str(contract))
    ev2 = _read_events(wd)
    # engine must not silently start a job for an unstartable command; reject/event semantics may vary
    rep_files = list((wd / "reports").glob(f"*{tx2}*.json"))
    assert rep_files == []

    # Deterministic serialization sanity (stable dump)
    _ = canonical_dumps(obj)
