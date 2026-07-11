"""Release-candidate gate (v661) structure + verdict logic.

The full gate runs many sub-gates (~minutes) so it is not invoked here; this pins the contract: the
curated gate list references real test files, and the strict-mode blocker logic is correct (a skipped
browser loop / missing public URL must BLOCK a real release candidate).
"""

from pathlib import Path

from tools.release_candidate_gate_v1 import _CRITICAL_GATE_TESTS, _gate_tests_detail, run_release_candidate

ROOT = Path(__file__).resolve().parents[1]


def test_gate_tests_detail_surfaces_failed_test_names_on_failure():
    # Regression: the step detail used to be just the final tally line
    # ("1 failed, 310 passed..."), discarding which test failed and why —
    # forcing a second manual re-run with full output every time a gate
    # reported BLOCKED. Now the FAILED/ERROR lines from pytest's own
    # short-summary section are preserved.
    stdout = "\n".join([
        "........F..............",
        "=========================== short test summary info ===========================",
        "FAILED tests/test_playable_beta_gate_v1.py::test_p1_optional_live_health_and_beta_start - AssertionError",
        "1 failed, 310 passed, 1 skipped in 1274.89s (0:21:14)",
    ])
    detail = _gate_tests_detail(1, stdout)
    assert "test_p1_optional_live_health_and_beta_start" in detail
    assert "1 failed, 310 passed" in detail


def test_gate_tests_detail_is_just_the_tally_line_on_success():
    stdout = "........................\n312 passed in 273.45s"
    assert _gate_tests_detail(0, stdout) == "312 passed in 273.45s"


def test_gate_tests_detail_handles_empty_stdout():
    assert _gate_tests_detail(1, "") == ""
    assert _gate_tests_detail(0, "") == ""


def test_critical_gate_list_references_real_tests():
    assert len(_CRITICAL_GATE_TESTS) >= 10
    for rel in _CRITICAL_GATE_TESTS:
        assert (ROOT / rel).exists(), f"curated gate test missing: {rel}"


def test_verdict_has_module_entrypoints():
    import tools.release_candidate_gate_v1 as rc
    assert callable(rc.run_release_candidate) and callable(rc.main)


def test_strict_mode_blocks_without_browser_or_public_url(monkeypatch):
    # In release-candidate mode, force "no chromium" and no base URL, and stub the heavy subprocesses so
    # only the blocker logic is exercised. The verdict must be a BLOCKED_* (never PASS).
    import tools.release_candidate_gate_v1 as rc

    class _R:
        returncode = 0
        stdout = "ok"

    monkeypatch.setattr(rc, "_chromium_ready", lambda: False)
    monkeypatch.setattr(rc.subprocess, "run", lambda *a, **k: _R())
    doc = run_release_candidate(base_url=None, release_candidate=True)
    assert doc["ok"] is False
    assert doc["verdict"].startswith("AURION_RELEASE_CANDIDATE_BLOCKED_")
    # Browser loop is covered by critical_gate_tests; without --base the public step blocks first.
    assert doc["verdict"] == "AURION_RELEASE_CANDIDATE_BLOCKED_PUBLIC_URL"
