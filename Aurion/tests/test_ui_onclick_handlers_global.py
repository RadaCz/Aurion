from __future__ import annotations
import pytest

pytestmark = [pytest.mark.ui]

from pathlib import Path

def test_ui_onclick_handlers_are_globally_exposed() -> None:
    """Inline HTML onclick handlers require global names.

    This test guards against shipping UI markup that references names
    which are not exposed on window.* (would manifest as ReferenceError in browser).
    """

    p = Path("clients/telegram_mini_app/static/index.html")
    assert p.exists(), "MiniApp index.html missing"
    s = p.read_text(encoding="utf-8")

    # Hardening block marker
    assert "UI GLOBAL EXPORTS (hardening)" in s

    # Known historic failure/typo names (must exist as exports/aliases)
    for name in [
        "forgeCraftSelected",
        "forceCraftSelected",
        "loadExpeditions",
        "sendExpedition",
        "startExpedition",
        "runFastExpeditionInstant",
        "runFastExpedition",
    ]:
        assert f"_expose('{name}'" in s or f"_expose(\"{name}\"" in s
