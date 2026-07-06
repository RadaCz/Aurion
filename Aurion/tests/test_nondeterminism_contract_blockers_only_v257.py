from __future__ import annotations

from pathlib import Path

from aurion_core.canonical_json import canonical_dumps


def test_nondeterminism_objective_ignores_warnings(tmp_path: Path) -> None:
    """v257 contract: only blockers_total affects nondeterminism_report_ok."""
    from aurion.ops.progress_proof_v1 import compute_objectives_v1

    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"
    queue_root = tmp_path / "queue"
    (work_root / "reports").mkdir(parents=True)
    queue_root.mkdir(parents=True)

    # Warnings present, but blockers_total==0.
    report = {
        "schema": "nondeterminism_report_v2",
        "ok": True,
        "blockers_total": 0,
        "warnings_total": 1,
        "blockers": [],
        "warnings": [
            {
                "code": "time.sleep",
                "path": "tools/some_polling_cli.py",
                "lineno": 1,
                "scope": "ops",
                "reason": "nondeterminism_pattern_in_ops_scope",
                "line": "time.sleep(1)",
            }
        ],
    }

    (work_root / "reports" / "nondeterminism_report.json").write_text(canonical_dumps(report), encoding="utf-8")

    obj = compute_objectives_v1(
        repo_root=repo_root,
        work_root=work_root,
        queue_root=queue_root,
        test_results=None,
        base_scoreboard={},
    )

    assert obj.get("nondeterminism_report_ok") is True
