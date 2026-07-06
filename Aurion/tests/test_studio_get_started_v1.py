"""Patch 656 — Studio products page Get Started section tests."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_HTML = (ROOT / "studio" / "ui" / "products.html").read_text(encoding="utf-8")


def test_studio_products_has_get_started_v1():
    assert "studioGetStarted" in _HTML


def test_studio_products_has_order_demo_hint_v1():
    assert "Order Demo" in _HTML or "Order" in _HTML


def test_studio_products_has_bundle_mention_v1():
    assert "bundle" in _HTML.lower() or "DEMO" in _HTML


def test_studio_products_has_audit_mention_v1():
    assert "auditovatelný" in _HTML or "manifest" in _HTML or "receipt" in _HTML
