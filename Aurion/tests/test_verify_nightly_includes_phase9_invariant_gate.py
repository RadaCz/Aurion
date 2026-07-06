from __future__ import annotations
import pytest

pytestmark = [pytest.mark.gate]

from pathlib import Path

def test_verify_nightly_includes_phase9_invariant_gate() -> None:
    """Nightly must run Phase 9 invariant gate (fail-closed hard invariants)."""
    root = Path(__file__).resolve().parents[1]
    s = (root / "verify.py").read_text(encoding="utf-8")
    assert "tools.phase9_invariant_gate" in s
