"""Patch 670 — Studio navigation has admin link."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_studio_products_nav_has_admin_link_v1():
    html = (ROOT / "studio" / "ui" / "products.html").read_text(encoding="utf-8")
    assert "admin.html" in html


def test_studio_products_nav_has_orders_link_v1():
    html = (ROOT / "studio" / "ui" / "products.html").read_text(encoding="utf-8")
    assert "orders.html" in html


def test_studio_admin_nav_has_products_link_v1():
    html = (ROOT / "studio" / "ui" / "admin.html").read_text(encoding="utf-8")
    assert "products.html" in html


def test_studio_admin_nav_has_orders_link_v1():
    html = (ROOT / "studio" / "ui" / "admin.html").read_text(encoding="utf-8")
    assert "orders.html" in html
