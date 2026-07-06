from __future__ import annotations

from pathlib import Path


def test_verify_cmd_present_and_readable() -> None:
    root = Path(__file__).resolve().parents[1]
    p = root / "cmd_legacy" / "VERIFY.cmd"
    assert p.exists(), "VERIFY.cmd missing"
    s = p.read_text(encoding="utf-8")
    assert "verify.py" in s.lower(), "VERIFY.cmd must invoke verify.py"
