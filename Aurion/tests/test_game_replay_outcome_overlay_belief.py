import pathlib


ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    p = ROOT / rel
    return p.read_text(encoding="utf-8")


def test_replay_panel_has_outcome_overlay_anchor():
    html = _read("clients/game_api/web_ui/index.html")
    assert 'id="replayOutcomeOverlay"' in html
    assert "Outcome overlay" in html


def test_ui_reports_renders_outcome_overlay():
    js = _read("clients/game_api/web_ui/ui/modules/ui_reports.js")
    assert "replayOutcomeOverlay" in js
    assert "__ui_reports__renderReplayOutcomeOverlay" in js
    assert "Outcome overlay" in js
