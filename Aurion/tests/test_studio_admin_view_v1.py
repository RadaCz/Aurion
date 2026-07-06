"""Patch 664 — Studio Admin View tests."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_HTML = (ROOT / "studio" / "ui" / "admin.html").read_text(encoding="utf-8")


def test_studio_admin_view_exists_v1():
    assert (ROOT / "studio" / "ui" / "admin.html").exists()


def test_studio_admin_has_health_card_v1():
    assert "healthCard" in _HTML


def test_studio_admin_has_orders_card_v1():
    assert "ordersCard" in _HTML or "ordersTable" in _HTML


def test_studio_admin_has_catalog_card_v1():
    assert "catalogCard" in _HTML or "catalogStat" in _HTML


def test_studio_admin_has_payment_status_v1():
    assert "paymentCard" in _HTML or "STUB" in _HTML or "payment" in _HTML.lower()


def test_studio_admin_is_readonly_operator_note_v1():
    assert "read-only" in _HTML or "Closed Alpha" in _HTML


def test_studio_admin_has_nav_links_v1():
    assert "products.html" in _HTML
    assert "orders.html" in _HTML


def test_studio_admin_has_system_checks_section_v1():
    assert "systemChecks" in _HTML or "System Check" in _HTML
