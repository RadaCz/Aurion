from __future__ import annotations
import pytest

pytestmark = [pytest.mark.ui, pytest.mark.contract]

from pathlib import Path

def test_ui_map_layout_contract_v63() -> None:
    """Hard contract: PLAY layout must be map-first and not regress into scroll-hell.

    This is a static guard: we do not run a browser here.
    """
    html_path = Path('clients/telegram_mini_app/static/index.html')
    assert html_path.exists(), 'missing mini app index.html'
    html = html_path.read_text(encoding='utf-8')

    # Map must have a compact legend (collapsible) to reduce vertical waste.
    assert 'id="mapLegendDetails"' in html

    # Map action buttons must exist and be sticky group (reduces scrolling while operating).
    assert 'id="mapActionButtons"' in html

    # PLAY shell must keep a wide map column + right sidebar on desktop.
    assert "gridTemplateColumns = 'minmax(640px, 1fr) 420px'" in html
