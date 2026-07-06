from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick, run
from game.client_writer import write_command


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _write_json(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_why_feed_renders_reason_map(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    # Enable WHY feed + reason rendering
    ux_cfg = {
        "schema": "ux_config_v1",
        "enable": {
            "why_feed": True,
            "reason_render": True,
        },
    }
    _write_json(wd / "ux_config.json", ux_cfg)

    # Register 2 players
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, client_request_id="reg1")
    write_command(str(wd), player_id="p2", command_type="REGISTER", payload={"nickname": "P2", "village_name": "V2", "x": 1, "y": 1}, client_request_id="reg2")
    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

    # Find villages
    villages = _load_json(wd / "villages.json").get("villages", {})
    v1 = next(vid for vid, v in villages.items() if isinstance(v, dict) and v.get("owner_id") == "p1")
    v2 = next(vid for vid, v in villages.items() if isinstance(v, dict) and v.get("owner_id") == "p2")

    # Attack without troops -> should be rejected with not_enough_troops
    world = _load_json(wd / "world.json")
    t = int(world.get("tick", 0) or 0)
    write_command(
        str(wd),
        player_id="p1",
        command_type="ATTACK",
        payload={"from_village_id": v1, "to_village_id": v2, "troops": {"militia": 1}},
        client_request_id="atk1",
        tick=t,
    )
    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

    feed = wd / "ui" / "why_feed.jsonl"
    assert feed.exists(), "why_feed.jsonl must exist when enabled"
    lines = [json.loads(x) for x in feed.read_text(encoding="utf-8").splitlines() if x.strip()]
    # must contain at least one COMMAND_REJECTED with the mapped reason
    hit = [x for x in lines if x.get("kind") == "COMMAND_REJECTED" and x.get("reason") == "not_enough_troops"]
    assert hit, "expected not_enough_troops entry in why feed"
    assert hit[-1].get("message") == "Not enough troops available.", "message must be rendered via reasons_v1.json"


def test_season_replay_bundle_written_when_enabled(tmp_path: Path) -> None:
    wd = tmp_path / "wd2"
    init_workdir(str(wd), seed=1, season_length_ticks=2)

    ux_cfg = {
        "schema": "ux_config_v1",
        "enable": {
            "season_replay_bundle": True,
        },
    }
    _write_json(wd / "ux_config.json", ux_cfg)

    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, client_request_id="reg1")

    # Run 3 ticks -> season end event is created at end_tick and applied next tick
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")
    run(str(wd), contract_path=contract, ticks=3)

    exports = wd / "exports"
    assert exports.exists(), "exports dir must exist"

    # Season end export
    end_exports = sorted([p for p in exports.glob("season_end_*_v1.json")])
    assert end_exports, "season end export must exist"
    export_doc = _load_json(end_exports[-1])
    rb = export_doc.get("replay_bundle")
    assert isinstance(rb, dict), "replay_bundle ref must exist in export"
    rb_path = rb.get("path")
    assert isinstance(rb_path, str) and rb_path, "replay_bundle path must be a string"
    assert (exports / rb_path).exists(), "replay bundle json must be written"

    rb_doc = _load_json(exports / rb_path)
    assert rb_doc.get("schema") == "season_replay_bundle_v1"
    assert "commands" in rb_doc and isinstance(rb_doc.get("commands"), list)
