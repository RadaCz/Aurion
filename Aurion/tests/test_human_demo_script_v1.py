"""Patch 694 — Human Demo Script tests."""
from __future__ import annotations
import pytest
from pathlib import Path
from tools.human_demo_script_v1 import generate_script, _SCRIPT


def test_human_demo_script_generates_file_v1(tmp_path):
    rp = tmp_path / "demo_script.md"
    doc = generate_script(report_path=rp)
    assert rp.exists()
    assert doc["ok"]


def test_human_demo_script_has_seven_steps_v1():
    assert _SCRIPT.count("## Step") == 7


def test_human_demo_script_mentions_product_demo_v1():
    assert "RUN_AURION_PRODUCT_DEMO" in _SCRIPT


def test_human_demo_script_mentions_closed_alpha_1_gate_v1():
    assert "RUN_CLOSED_ALPHA_1" in _SCRIPT


def test_human_demo_script_has_prerequisites_v1():
    assert "Prerequisites" in _SCRIPT or "prerequisites" in _SCRIPT.lower()


def test_human_demo_script_has_limitations_section_v1():
    assert "Known Limitations" in _SCRIPT


def test_human_demo_script_has_no_public_launch_v1():
    assert "No public launch" in _SCRIPT


def test_human_demo_script_has_evidence_step_v1():
    assert "Evidence" in _SCRIPT or "evidence" in _SCRIPT.lower()
