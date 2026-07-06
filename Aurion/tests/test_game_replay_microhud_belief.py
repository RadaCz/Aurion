import pathlib


ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    p = ROOT / rel
    return p.read_text(encoding="utf-8")


def test_replay_panel_has_microhud_anchor():
    html = _read("clients/game_api/web_ui/index.html")
    assert 'id="replayPanel"' in html
    assert 'id="replayOutcomeHud"' in html


def test_ui_reports_renders_microhud():
    js = _read("clients/game_api/web_ui/ui/modules/ui_reports.js")
    assert "replayOutcomeHud" in js
    assert "__ui_reports__renderReplayOutcomeHud" in js
    assert "Replay micro-HUD" in js
