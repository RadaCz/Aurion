from __future__ import annotations
import pytest

pytestmark = [pytest.mark.gate]

from pathlib import Path

def test_verify_nightly_includes_phase2_1_metrics_gate() -> None:
    txt = Path("verify.py").read_text(encoding="utf-8")
    assert "tools.phase2_1_metrics_gate" in txt
