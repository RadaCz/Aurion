from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_web_ui_travian_tabs_are_csp_safe_v1():
    text = _read("clients/game_api/web_ui/index.html")

    for tab_id in [
        "tab_map",
        "tab_village",
        "tab_inbox",
        "tab_reports",
        "tab_leaderboard",
        "tab_more",
    ]:
        marker = f'id="{tab_id}"'
        assert marker in text
        start = text.index(marker)
        end = text.find(">", start)
        tag = text[start:end]
        assert "onclick=" not in tag
        assert "data-travian-tab=" in tag


def test_telegram_ui_travian_tabs_are_csp_safe_v1():
    text = _read("clients/telegram_mini_app/static/index.html")

    for tab_id in [
        "tab_map",
        "tab_village",
        "tab_inbox",
        "tab_reports",
        "tab_leaderboard",
        "tab_more",
    ]:
        marker = f'id="{tab_id}"'
        assert marker in text
        start = text.index(marker)
        end = text.find(">", start)
        tag = text[start:end]
        assert "onclick=" not in tag
        assert "data-travian-tab=" in tag
