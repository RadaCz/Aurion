"""Smoke test: AURION_START verify tiers dispatch."""

from __future__ import annotations

from pathlib import Path


def test_aurion_start_verify_default_uses_dev_tests():
    text = (Path(__file__).resolve().parents[1] / "AURION_START.cmd").read_text(encoding="utf-8")
    assert "run_dev_tests_v1" in text
    assert ":VERIFY_LEGACY" in text


def test_aurion_start_has_verify_rc_and_full():
    text = (Path(__file__).resolve().parents[1] / "AURION_START.cmd").read_text(encoding="utf-8")
    assert ":VERIFY_RC" in text
    assert ":VERIFY_RELEASE" in text
    assert ":VERIFY_FULL" in text
    assert "release_candidate_gate_v1" in text
    assert "pytest_canonical" in text


def test_aurion_start_cd_root():
    text = (Path(__file__).resolve().parents[1] / "AURION_START.cmd").read_text(encoding="utf-8")
    assert 'cd /d "%ROOT%"' in text


def test_aurion_start_rc_alias():
    text = (Path(__file__).resolve().parents[1] / "AURION_START.cmd").read_text(encoding="utf-8")
    assert 'if /I "%ACTION%"=="rc" goto :VERIFY_RC' in text
