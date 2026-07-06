"""Player UI must not read like an audit dashboard."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "aurion_web" / "js" / "reports.js",
    ROOT / "aurion_web" / "i18n" / "en.js",
]


def test_player_ui_does_not_say_proof_as_primary_copy():
    txt = "\n".join(p.read_text(encoding="utf-8") for p in FILES)
    assert "Reports & proof" not in txt
    assert "verifiable traces" not in txt
