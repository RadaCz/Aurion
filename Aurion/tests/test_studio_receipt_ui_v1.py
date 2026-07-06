"""Patch 666 — Studio Receipt UI structure tests."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_HTML = (ROOT / "studio" / "ui" / "receipt.html").read_text(encoding="utf-8")


def test_studio_receipt_exists_v1():
    assert (ROOT / "studio" / "ui" / "receipt.html").exists()


def test_studio_receipt_has_order_id_input_v1():
    assert "order_id" in _HTML


def test_studio_receipt_has_sha256_verify_v1():
    assert "sha256" in _HTML.lower() or "bundle_verify" in _HTML


def test_studio_receipt_has_demo_download_v1():
    assert "DEMO" in _HTML or "demo" in _HTML.lower()


def test_studio_receipt_has_full_download_v1():
    assert "FULL" in _HTML or "full" in _HTML.lower()


def test_studio_receipt_has_status_badges_v1():
    assert "badge" in _HTML


def test_studio_receipt_is_readonly_v1():
    assert "Read-only" in _HTML or "read-only" in _HTML.lower() or "read only" in _HTML.lower()
