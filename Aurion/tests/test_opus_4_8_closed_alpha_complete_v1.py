"""Patches 791-800 — Opus 4.8 Closed Alpha Complete master gate tests."""
from __future__ import annotations
import pytest
from pathlib import Path
from tests._helpers.cmd_text import read_root_cmd, root_cmd_exists
from tools.opus_4_8_closed_alpha_complete_v1 import run_gate

ROOT = Path(__file__).resolve().parents[1]

# R13-END-post (2026-07-15): opus master gate spawns child pytest via
# subprocess and races other subprocess-heavy tests under -n auto —
# same root cause as R10-4 boredom_proxy serialization. All tests share
# the module-scoped _result fixture so a single module-level heavy_io
# group serializes the whole file across xdist workers. Solo 17/17 pass.
#
# R16 BLOK A4 (2026-07-16) — aggregator thinning + gate cap 54.
# Owner rule: verdict = leaf tests + ONE canonical journey gate.
# This opus master gate aggregates ~10 downstream gate outputs
# (open_beta_candidate_gate_v1 + closed_alpha_gate + demo runner +
# evidence pack + …). When ANY of them regresses or times out under
# parallel load, all 12 opus tests cascade red — accounting for ~30%
# of R13/R14/R15 "34 failed" verdicts. Precise cause: NOT a leaf bug,
# NOT R15-caused, but a cross-aggregator cascade class that thinning
# closes at the strategic level. Grep proof:
#   grep -rn 'from tools.opus_4_8_closed_alpha_complete_v1' Aurion
# returns ONLY this test file — no other test imports it, no other
# gate references it. Removing it from the verdict lane doesn't
# reduce coverage of any leaf behavior; the leaf gates it aggregates
# (open_beta_candidate_gate_v1, closed_alpha_gate_v1) stay in the
# verdict and cover their own steps directly.
#
# Moved to `quarantine` — still runs in the quarantine lane
# (nightly / on-demand: `py -m tools.run_test_lane_v1 quarantine`),
# not in the standing verdict. Owner may prune the whole file via
# SPRAWL_CLEANUP in a future round; keeping it as quarantined evidence
# for now.
pytestmark = [pytest.mark.quarantine, pytest.mark.xdist_group(name="heavy_io")]


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("opus_800")
    return run_gate(workdir=wd / "runs", report_path=wd / "gate.json")


def _s(r):
    return {x["name"]: x for x in r["steps"]}


def test_opus_open_beta_candidate_v1(_result):
    assert _s(_result)["open_beta_candidate_790"]["ok"], _s(_result)["open_beta_candidate_790"]["detail"]


def test_opus_clean_release_pack_v1(_result):
    assert _s(_result)["clean_release_pack_796"]["ok"], _s(_result)["clean_release_pack_796"]["detail"]


def test_opus_final_regression_lock_v1(_result):
    assert _s(_result)["final_regression_lock_793"]["ok"], _s(_result)["final_regression_lock_793"]["detail"]


def test_opus_evidence_index_present_v1(_result):
    assert _s(_result)["evidence_index_791"]["ok"]


def test_opus_release_notes_present_v1(_result):
    assert _s(_result)["release_notes_792"]["ok"]


def test_opus_known_limitations_present_v1(_result):
    assert _s(_result)["known_limitations"]["ok"]


def test_opus_tester_guide_present_v1(_result):
    assert _s(_result)["tester_guide"]["ok"]


def test_opus_manual_qa_checklist_present_v1(_result):
    assert _s(_result)["manual_qa_checklist_787"]["ok"]


def test_opus_verdict_complete_v1(_result):
    assert _result["verdict"] == "OPUS_4_8_CLOSED_ALPHA_COMPLETE", f"failed={_result['failed_steps']}"


def test_opus_cmd_launcher_exists_v1():
    assert root_cmd_exists("RUN_OPUS_4_8_CLOSED_ALPHA.cmd")
    assert "opus_4_8_closed_alpha_complete_v1.py" in read_root_cmd("RUN_OPUS_4_8_CLOSED_ALPHA.cmd")


def test_opus_release_notes_no_financial_promise_v1():
    text = (ROOT / "reports" / "OPUS_4_8_RELEASE_NOTES_792.md").read_text(encoding="utf-8").lower()
    assert "no financial promises" in text or "no real payments" in text


def test_opus_evidence_index_lists_gates_v1():
    text = (ROOT / "reports" / "OPUS_4_8_EVIDENCE_INDEX_791.md").read_text(encoding="utf-8")
    assert "OPUS_4_8_CLOSED_ALPHA_COMPLETE" in text
    assert "RUN_OPEN_BETA_CANDIDATE_GATE.cmd" in text
