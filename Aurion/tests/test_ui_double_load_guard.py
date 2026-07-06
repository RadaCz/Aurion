from __future__ import annotations
import pytest

pytestmark = [pytest.mark.ui]

from pathlib import Path

def test_ui_core_impl_has_singleton_guard() -> None:
    """UI must survive accidental double-load of ui_core_impl.js.

    Without a singleton guard, a second script load can redeclare top-level const/let
    bindings and hard-crash the UI.
    """
    root = Path(__file__).resolve().parents[1]
    p = root / "clients" / "telegram_mini_app" / "static" / "ui" / "ui_core_impl.js"
    txt = p.read_text(encoding="utf-8")
    assert "window.__AURION_UI_CORE_IMPL_LOADED" in txt
