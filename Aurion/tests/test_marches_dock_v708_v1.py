"""v708 marches dock wiring."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def test_marches_dock_wiring():
    play = (WEB / "play.html").read_text(encoding="utf-8")
    js = (WEB / "js/marches_dock.js").read_text(encoding="utf-8")
    assert "marchesDock" in play
    assert "marches_dock.js" in play
    assert 'data-testid="marches-dock"' in js
    assert "marches-incoming" in js
    assert "marches-outgoing" in js
