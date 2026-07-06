from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.longrun

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command
from game.mvp.alliances import create_alliance


def _write_world_config(path: Path) -> None:
    # Conflict knobs ON, but avoid season auto-trigger/freeze during long-run.
    cfg = {
        "profile": "test_longrun",
        "season": {"auto_trigger": False},
        "conflict": {
            "stagnation": {"enabled": True, "idle_ticks": 5, "decay_bp": 10},
            "region_tax": {
                "enabled": True,
                "tax_bp": 5,
                "recipient": "alliance_treasury",
                "max_treasury_per_resource": 500,
            },
        },
    }
    path.write_text(json.dumps(cfg, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def test_longrun_invariants_treasury_cap_and_starvation_not_runaway(tmp_path: Path) -> None:
    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=10_000)
    (wd / "contract.json").write_text("{}", encoding="utf-8")
    _write_world_config(wd / "world_config.json")

    write_command(
        str(wd),
        player_id="p1",
        command_type="REGISTER",
        payload={"nickname": "P1", "village_name": "V1", "x": 1, "y": 1},
        client_request_id="reg1",
    )
    write_command(
        str(wd),
        player_id="p2",
        command_type="REGISTER",
        payload={"nickname": "P2", "village_name": "V2", "x": 2, "y": 2},
        client_request_id="reg2",
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Create an alliance for p1 so region tax has a deterministic recipient.
    # Alliance creation is a server-side API, not a client command.
    create_alliance(str(wd), player_id="p1", tag="AAA", name="Alpha")

    # Long-run ticks.
    for _ in range(1200):
        run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Treasury cap must hold.
    alliances = json.loads((wd / "alliances.json").read_text(encoding="utf-8"))
    a = (alliances.get("alliances") or {}).get("AAA")
    treasury = (a.get("treasury") or {}) if isinstance(a, dict) else {}
    for k, v in treasury.items():
        assert int(v) <= 500

    # Starvation shouldn't spiral infinitely; the audit log is OPS-only but must stay bounded.
    sp = wd / "ops" / "starvation_audit.jsonl"
    if sp.exists():
        lines = [ln for ln in sp.read_text(encoding="utf-8").splitlines() if ln.strip()]
        assert len(lines) <= 800
