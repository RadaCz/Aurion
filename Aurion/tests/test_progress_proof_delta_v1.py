from __future__ import annotations

from aurion.ops.progress_proof_v1 import delta_v1


def test_progress_delta_verdicts() -> None:
    before = {
        "objectives": {
            "nondeterminism_report_ok": False,
            "repo_hygiene_pass": True,
            "tests_profiles": {"core": True, "studio": True, "game": True},
            "status_totals": {"done_total": 1, "failed_total": 0, "no_progress_total": 0},
        },
    }
    after = {
        "objectives": {
            "nondeterminism_report_ok": True,
            "repo_hygiene_pass": True,
            "tests_profiles": {"core": True, "studio": True, "game": True},
            "status_totals": {"done_total": 1, "failed_total": 0, "no_progress_total": 0},
        },
    }

    d1 = delta_v1(before=before, after=after)
    assert d1.verdict == "IMPROVED"

    d2 = delta_v1(before=after, after=after)
    assert d2.verdict == "SAME"

    regressed = {
        **after,
        "objectives": {
            **after["objectives"],
            "nondeterminism_report_ok": False,
        },
    }
    d3 = delta_v1(before=after, after=regressed)
    assert d3.verdict == "REGRESSED"