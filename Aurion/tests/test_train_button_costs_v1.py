"""Train buttons show cost + time (UI audit #14 / P1 #10).

"Train +1 / Train +5" without cost or duration is not Travian bookkeeping.
The status projection exposes the unit-economy SSOT (unit_train_cost /
unit_train_duration — linear cost, flat batch duration) and the army roster
renders a per-unit cost line from it. No numbers are invented client-side.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.status_cli import read_status_summary
from game.mvp.unit_economy import unit_train_cost, unit_train_duration

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_status_exposes_unit_economy_matching_ssot(tmp_path: Path):
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    (wd / "contract.json").write_text('{"schema":"contract_v0","world_seed":"1"}', encoding="utf-8")
    write_command(str(wd), player_id="p1", command_type="REGISTER",
                  payload={"nickname": "T", "village_name": "V", "x": 5, "y": 5},
                  client_request_id="reg")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    st = read_status_summary(str(wd), player_id="p1")
    ue = st.get("unit_economy")
    assert isinstance(ue, dict), "status must expose unit_economy"
    for unit in ("militia", "archer", "scout"):
        row = ue.get(unit)
        assert isinstance(row, dict), f"unit_economy missing {unit}"
        assert row.get("cost") == unit_train_cost(unit, amount=1)
        assert int(row.get("duration_ticks")) == int(unit_train_duration(unit, amount=1))


def test_army_roster_renders_cost_line_from_status():
    src = _read("js/army.js")
    assert "unit_economy" in src, "army roster must read status.unit_economy"
    assert 'army-train-cost-' in src, "cost line needs a per-unit testid"
    assert "army.trainCostLine" in src, "cost line copy must come from i18n"


def test_train_cost_i18n_keys_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    assert '"army.trainCostLine"' in en
    assert '"army.trainCostLine"' in cs
