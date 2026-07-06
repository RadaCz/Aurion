from __future__ import annotations

import json
from pathlib import Path

from aurion.tools.backlog_loop_cli import main as backlog_main


def _write_json(path: Path, obj: object) -> None:
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def test_backlog_loop_moves_items_and_writes_audit(tmp_path: Path) -> None:
    backlog_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    backlog_root.mkdir(parents=True, exist_ok=True)
    work_root.mkdir(parents=True, exist_ok=True)

    # backlog structure created by tool
    (backlog_root / "backlog").mkdir(parents=True, exist_ok=True)

    # Item A expects a file that we will create in its workdir via pre-seeded workdir.
    item_a = {
        "goal": "A",
        "scope": ["aurion_core/"],
        "success_criteria": ["file_exists:ok.json"],
        "constraints": {"no_nondeterminism": True},
        "max_iterations": 1,
    }
    # Item B has no file expectation -> will REJECT because criteria_empty (NO-OP FREEZE forbidden).
    item_b = {
        "goal": "B",
        "scope": ["aurion_core/"],
        "success_criteria": [],  # Empty criteria -> REJECT with criteria_empty
        "constraints": {"no_nondeterminism": True},
        "max_iterations": 1,
    }

    # Filenames chosen so B runs after A.
    a_path = backlog_root / "backlog" / "001_a.json"
    b_path = backlog_root / "backlog" / "002_b.json"
    _write_json(a_path, item_a)
    _write_json(b_path, item_b)

    # Pre-seed expected file for item A: we don't know contract_id before run, but contract_id is
    # hash-based; instead we allow A to FAIL and validate move to failed. This keeps the test
    # independent of core internals.

    rc = backlog_main(["prog", str(backlog_root), str(work_root), "--max", "2"])
    assert rc == 0

    done_dir = backlog_root / "done"
    failed_dir = backlog_root / "failed"
    assert done_dir.exists()
    assert failed_dir.exists()

    # A should go to failed (missing ok.json), B to failed (policy_reject due to criteria_empty).
    failed_files = sorted([p.name for p in failed_dir.iterdir() if p.is_file()])
    assert len(failed_files) == 2
    assert any("001_a.json" in f for f in failed_files)
    assert any("002_b.json" in f for f in failed_files)

    audit = work_root / ".aurion" / "backlog_audit.jsonl"
    assert audit.exists()
    lines = [line for line in audit.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 2
    ev0 = json.loads(lines[0])
    ev1 = json.loads(lines[1])
    assert ev0["seq"] == 1
    assert ev1["seq"] == 2
    assert ev0["work_item_file"] == "001_a.json"
    assert ev1["work_item_file"] == "002_b.json"
    assert ev0["verdict"] in ("FREEZE", "ROLLBACK")
    assert ev1["verdict"] == "POLICY_REJECT"  # Item B rejected due to criteria_empty

    state = _read_json(work_root / ".aurion" / "backlog_state.json")
    assert isinstance(state, dict)
    assert state["next_seq"] == 3


def test_backlog_loop_no_backlog(tmp_path: Path) -> None:
    backlog_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    backlog_root.mkdir(parents=True, exist_ok=True)
    work_root.mkdir(parents=True, exist_ok=True)
    # no backlog items
    rc = backlog_main(["prog", str(backlog_root), str(work_root)])
    assert rc == 0


def test_backlog_loop_retry_policy_keeps_item_in_backlog(tmp_path: Path) -> None:
    backlog_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    backlog_root.mkdir(parents=True, exist_ok=True)
    work_root.mkdir(parents=True, exist_ok=True)

    (backlog_root / "backlog").mkdir(parents=True, exist_ok=True)

    # This item will FAIL (missing file_exists), but is allowed to retry twice.
    item = {
        "goal": "RetryMe",
        "scope": ["aurion_core/"],
        "success_criteria": ["file_exists:never.json"],
        "constraints": {"no_nondeterminism": True},
        "max_iterations": 1,
        "retries_max": 2,
    }
    p = backlog_root / "backlog" / "001_retry.json"
    _write_json(p, item)

    # First run: should RETRY and keep the file in backlog.
    rc1 = backlog_main(["prog", str(backlog_root), str(work_root), "--max", "1"])
    assert rc1 == 0
    assert (backlog_root / "backlog" / "001_retry.json").exists()
    assert not any((backlog_root / "failed").iterdir())

    state1 = _read_json(work_root / ".aurion" / "backlog_state.json")
    assert isinstance(state1, dict)
    attempts = state1.get("attempts")
    assert isinstance(attempts, dict)
    assert attempts.get("001_retry.json") == 1

    # Second run: still RETRY.
    rc2 = backlog_main(["prog", str(backlog_root), str(work_root), "--max", "1"])
    assert rc2 == 0
    assert (backlog_root / "backlog" / "001_retry.json").exists()

    state2 = _read_json(work_root / ".aurion" / "backlog_state.json")
    assert isinstance(state2, dict)
    attempts2 = state2.get("attempts")
    assert isinstance(attempts2, dict)
    assert attempts2.get("001_retry.json") == 2

    # Third run: retries exhausted -> move to failed.
    rc3 = backlog_main(["prog", str(backlog_root), str(work_root), "--max", "1"])
    assert rc3 == 0
    assert not (backlog_root / "backlog" / "001_retry.json").exists()
    failed_files = [p.name for p in (backlog_root / "failed").iterdir() if p.is_file()]
    assert len(failed_files) == 1
    assert failed_files[0].endswith("001_retry.json")


def test_backlog_status_report_is_json(tmp_path: Path, capsys) -> None:
    backlog_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    backlog_root.mkdir(parents=True, exist_ok=True)
    work_root.mkdir(parents=True, exist_ok=True)

    (backlog_root / "backlog").mkdir(parents=True, exist_ok=True)
    _write_json(
        backlog_root / "backlog" / "001_a.json",
        {
            "goal": "A",
            "scope": ["aurion_core/"],
            "success_criteria": [],
            "constraints": {"no_nondeterminism": True},
            "max_iterations": 1,
            "priority": 5,
        },
    )
    # status
    rc = backlog_main(["prog", str(backlog_root), str(work_root), "--status"])
    assert rc == 0
    out = capsys.readouterr().out
    obj = json.loads(out)
    assert isinstance(obj, dict)
    assert "counts" in obj
    assert obj["counts"]["backlog"] == 1
    assert obj["next_items"] == ["001_a.json"]


def test_backlog_policy_rejects_smoke_without_file_exists_anchor(tmp_path: Path) -> None:
    backlog_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    backlog_root.mkdir(parents=True, exist_ok=True)
    work_root.mkdir(parents=True, exist_ok=True)

    (backlog_root / "backlog").mkdir(parents=True, exist_ok=True)

    # Smoke items must include an explicit proof anchor (file_exists:...).
    item = {
        "goal": "Smoke",
        "scope": ["aurion_core/"],
        "success_criteria": [],
        "constraints": {"no_nondeterminism": True},
        "max_iterations": 1,
        "smoke": True,
    }
    p = backlog_root / "backlog" / "001_smoke.json"
    _write_json(p, item)

    rc = backlog_main(["prog", str(backlog_root), str(work_root), "--max", "1"])
    assert rc == 0
    assert not (backlog_root / "backlog" / "001_smoke.json").exists()
    failed_files = [pp.name for pp in (backlog_root / "failed").iterdir() if pp.is_file()]
    assert len(failed_files) == 1
    assert failed_files[0].endswith("001_smoke.json")

    lines = [line for line in (work_root / ".aurion" / "backlog_audit.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    ev0 = json.loads(lines[0])
    assert ev0["verdict"] in ("POLICY_REJECT", "INVALID")
    assert ev0.get("policy_errors")


def test_backlog_policy_rejects_high_risk_without_no_nondeterminism(tmp_path: Path) -> None:
    backlog_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    backlog_root.mkdir(parents=True, exist_ok=True)
    work_root.mkdir(parents=True, exist_ok=True)

    (backlog_root / "backlog").mkdir(parents=True, exist_ok=True)

    item = {
        "goal": "HighRisk",
        "scope": ["aurion_core/"],
        "success_criteria": ["file_exists:ok.json"],
        "constraints": {},
        "max_iterations": 1,
        "risk_level": "HIGH",
    }
    p = backlog_root / "backlog" / "001_high.json"
    _write_json(p, item)

    rc = backlog_main(["prog", str(backlog_root), str(work_root), "--max", "1"])
    assert rc == 0
    assert not (backlog_root / "backlog" / "001_high.json").exists()
    failed_files = [pp.name for pp in (backlog_root / "failed").iterdir() if pp.is_file()]
    assert len(failed_files) == 1
    assert failed_files[0].endswith("001_high.json")

    lines = [line for line in (work_root / ".aurion" / "backlog_audit.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    ev0 = json.loads(lines[0])
    assert ev0["verdict"] == "POLICY_REJECT"
    assert ev0.get("policy_errors")
