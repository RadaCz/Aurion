"""Release-candidate gate (v661) structure + verdict logic.

The full gate runs many sub-gates (~minutes) so it is not invoked here; this pins the contract: the
curated gate list references real test files, and the strict-mode blocker logic is correct (a skipped
browser loop / missing public URL must BLOCK a real release candidate).
"""

from pathlib import Path

from tools.release_candidate_gate_v1 import _CRITICAL_GATE_TESTS, run_release_candidate

ROOT = Path(__file__).resolve().parents[1]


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
