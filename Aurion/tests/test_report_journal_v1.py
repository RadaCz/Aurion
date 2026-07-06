"""Patch 722 — Report Journal tests."""
from __future__ import annotations
import json
from pathlib import Path
from tools.report_journal_v1 import build_journal, run_journal

ROOT = Path(__file__).resolve().parents[1]


def _seed_workdir(wd: Path) -> None:
    reports = wd / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "last_action_p1.json").write_text(
        json.dumps({"tick": 3, "summary": "built a farm"}), encoding="utf-8")
    (reports / "production_applied_v1_tick_0_village_v.json").write_text(
        json.dumps({"tick": 0}), encoding="utf-8")
    (reports / "production_applied_v1_tick_1_village_v.json").write_text(
        json.dumps({"tick": 1}), encoding="utf-8")
    (reports / "game_battle_replays.json").write_text(
        json.dumps({"tick": 2}), encoding="utf-8")


def test_report_journal_tool_exists_v1():
    assert (ROOT / "tools" / "report_journal_v1.py").exists()


def test_report_journal_aggregates_events_v1(tmp_path):
    _seed_workdir(tmp_path)
    doc = build_journal(workdir=tmp_path, limit=20)
    assert doc["schema"] == "report_journal_v1"
    assert doc["total_events"] >= 4
    kinds = set(doc["kinds"])
    assert "action" in kinds
    assert "production" in kinds


def test_report_journal_sorted_by_tick_v1(tmp_path):
    _seed_workdir(tmp_path)
    doc = build_journal(workdir=tmp_path, limit=20)
    ticks = [e["tick"] for e in doc["journal"]]
    assert ticks == sorted(ticks), "journal must be chronological"


def test_report_journal_respects_limit_v1(tmp_path):
    _seed_workdir(tmp_path)
    doc = build_journal(workdir=tmp_path, limit=2)
    assert doc["shown"] <= 2


def test_report_journal_empty_workdir_is_ok_v1(tmp_path):
    doc = build_journal(workdir=tmp_path, limit=20)
    assert doc["ok"] is True
    assert doc["total_events"] == 0


def test_report_journal_writes_report_v1(tmp_path):
    _seed_workdir(tmp_path)
    rp = tmp_path / "journal.json"
    run_journal(workdir=tmp_path, report_path=rp, limit=20)
    assert rp.exists()
    raw = json.loads(rp.read_text(encoding="utf-8"))
    assert raw["schema"] == "report_journal_v1"
