import pytest

pytestmark = [pytest.mark.ui, pytest.mark.contract]

from pathlib import Path

def test_village_scene_card_exists_and_is_wired():
    """UI contract: Village tab must show a visual village surface with fixed build pads.

    This is a static contract test (no browser): ensures the MiniApp HTML contains
    the required DOM ids and that the Travian shell moves the scene card into the
    Village tab.
    """

    p = Path('clients/telegram_mini_app/static/index.html')
    html = p.read_text(encoding='utf-8')

    assert 'id="villageSceneCard"' in html
    assert 'id="villageSlots"' in html
    assert 'const VILLAGE_PADS' in html
    assert 'function renderVillageScene' in html

    # Tab wiring
    assert 'move("villageSceneCard", mapSlot)' in html
    assert "_expose('renderVillageScene'" in html
