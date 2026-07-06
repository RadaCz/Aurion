"""Phase B readiness gate — packet/tools ready; empty triage stays INCOMPLETE."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_phase_b_readiness_gate_passes(tmp_path: Path) -> None:
    from tools.phase_b_readiness_gate_v1 import run_gate

    doc = run_gate(report_dir=tmp_path)
    assert doc["verdict"] == "PHASE_B_READINESS_READY"
    assert doc["ok"] is True
    assert (tmp_path / "phase_b_readiness_gate_v1.json").is_file()


def test_empty_triage_template_is_incomplete() -> None:
    from tools.human_playtest_triage_v1 import build_answers_template, classify_triage

    template = build_answers_template(build_version="v666")
    triage = classify_triage(template)
    assert triage["verdict"] == "HUMAN_PLAYTEST_TRIAGE_INCOMPLETE"
    assert triage["ok"] is False


def test_phase_b_gate_cli(tmp_path: Path) -> None:
    from tools.phase_b_readiness_gate_v1 import main

    assert main(["--report-dir", str(tmp_path / "cli")]) == 0
    raw = json.loads((tmp_path / "cli" / "phase_b_readiness_gate_v1.json").read_text(encoding="utf-8"))
    assert raw["schema"] == "phase_b_readiness_gate_v1"
