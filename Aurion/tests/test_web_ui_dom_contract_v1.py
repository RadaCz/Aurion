from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


REQUIRED_IDS = [
    "travianRoot",
    "travianTopbar",
    "travianRes",
    "travianMapSlot",
    "travianSideSlot",
    "travianLeaderboardSlot",
    "playCard",
    "villageSceneCard",
    "villageBoardCard",
    "villageHomeCard",
    "mapCard",
    "playMapGrid",
    "tileActionCard",
    "tileInfoPlay",
]


def _assert_ids(rel: str) -> None:
    text = (ROOT / rel).read_text(encoding="utf-8")
    for dom_id in REQUIRED_IDS:
        assert f'id="{dom_id}"' in text, f"{rel} missing #{dom_id}"


def test_web_ui_dom_contract_v1():
    _assert_ids("clients/game_api/web_ui/index.html")


def test_telegram_ui_dom_contract_v1():
    _assert_ids("clients/telegram_mini_app/static/index.html")
