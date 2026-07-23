"""v708 marches dock wiring."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def test_marches_dock_wiring():
    # UI-diet slice C: marches are folded into the consolidated Active Orders panel — the dedicated
    # dock element is gone from play.html and marches_dock.js self-suppresses into Active Orders.
    play = (WEB / "play.html").read_text(encoding="utf-8")
    js = (WEB / "js/marches_dock.js").read_text(encoding="utf-8")
    assert 'id="marchesDock"' not in play
    assert "Subsumed by the consolidated Active Orders panel" in js
    assert "marches-incoming" in js
    assert "marches-outgoing" in js
