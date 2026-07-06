from __future__ import annotations
import pytest

pytestmark = [pytest.mark.gate]

from tools.phase2_1_metrics_gate import evaluate_phase2_1_metrics

def test_phase2_1_metrics_gate_pass() -> None:
    rep = {
        "blackout": {
            "status": "ok",
            "ticks_per_second": 1.5,
            "commands_written_total": 100,
            "commands_rejected": 50,
            "battles": 3,
        }
    }
    v = evaluate_phase2_1_metrics(report=rep, min_tps=0.8, max_reject_ratio=0.9, min_battles=1)
    assert v["ok"] is True

def test_phase2_1_metrics_gate_fail_on_zero_battles() -> None:
    rep = {
        "blackout": {
            "status": "ok",
            "ticks_per_second": 2.0,
            "commands_written_total": 10,
            "commands_rejected": 0,
            "battles": 0,
        }
    }
    v = evaluate_phase2_1_metrics(report=rep, min_tps=0.8, max_reject_ratio=0.9, min_battles=1)
    assert v["ok"] is False
    assert "battles_below_min" in v["reasons"]
