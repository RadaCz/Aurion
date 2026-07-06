from __future__ import annotations

from pathlib import Path


def _read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_portal_home_has_studio_featured_and_orders_links() -> None:
    root = Path(__file__).resolve().parents[1]
    html = _read_text(root / "aurion_web" / "index.html")
    assert "/studio/?featured=1" in html
    assert "/studio/?orders=1" in html


def test_studio_launcher_supports_featured_and_orders_modes() -> None:
    root = Path(__file__).resolve().parents[1]
    html = _read_text(root / "aurion_web" / "studio" / "index.html")
    assert "featured_template_id" in html
    assert "parseLauncherMode" in html
    assert "open_featured" in html
    assert "open_orders" in html


def test_product_receipt_panel_has_receipt_link_buttons() -> None:
    root = Path(__file__).resolve().parents[1]
    html = _read_text(root / "studio" / "ui" / "product.html")
    assert "btn_copy_receipt_link" in html
    assert "btn_open_my_orders" in html
