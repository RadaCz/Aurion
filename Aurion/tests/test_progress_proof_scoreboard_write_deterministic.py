from __future__ import annotations

import json
from pathlib import Path

from aurion.ops.progress_proof_v1 import write_truth_scoreboard_v1


def test_truth_scoreboard_write_is_deterministic(tmp_path: Path) -> None:
    work_root = tmp_path / "work"
    (work_root / ".aurion" / "status").mkdir(parents=True)

    sb = {
        "schema": "scoreboard_v1",
        "version": "v1",
        "updated_by": "test",
        "objectives": {
            "nondeterminism_report_ok": True,
            "tests_core_pass": True,
            "tests_studio_pass": False,
            "done_count": 1,
            "failed_count": 0,
        },
    }

    p1 = write_truth_scoreboard_v1(workdir=work_root, scoreboard=sb)
    b1 = p1.read_bytes()
    p2 = write_truth_scoreboard_v1(workdir=work_root, scoreboard=sb)
    b2 = p2.read_bytes()
    assert p1 == p2
    assert b1 == b2

    loaded = json.loads(p1.read_text(encoding="utf-8"))
    assert loaded.get("schema") == "scoreboard_v1"
    assert isinstance(loaded.get("objectives"), dict)