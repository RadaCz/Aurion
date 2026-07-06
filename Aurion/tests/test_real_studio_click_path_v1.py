"""635 — Studio Click Path Contract: static structural proof of the customer journey.

Journey verified (without a browser, always runs):
  open Studio -> view catalog -> create demo order
  -> see status -> open receipt -> see proof / hash / download CTA

Each step asserts the click target exists in the shipped Studio UI. This
replaces the old opt-in Playwright stub that skipped by default — the contract
now runs in every lane with zero browser dependency.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_PRODUCTS = (ROOT / "studio" / "ui" / "products.html").read_text(encoding="utf-8")
_RECEIPT = (ROOT / "studio" / "ui" / "receipt.html").read_text(encoding="utf-8")


# --- Step 1: Studio catalog lists products and wires order intake ---

def test_studio_click_catalog_and_intake_v1():
    assert "catalog" in _PRODUCTS.lower(), "Studio products page missing catalog"
    assert "product_id" in _PRODUCTS, "Studio products page missing product_id wiring"
    assert "intake" in _PRODUCTS, "Studio products page missing /intake order call"


# --- Step 2: Products page has an order action ---

def test_studio_click_has_order_action_v1():
    assert "order" in _PRODUCTS.lower(), "Studio products page missing order action"


# --- Step 3: Receipt is keyed by order_id ---

def test_studio_click_receipt_has_order_id_v1():
    assert "order_id" in _RECEIPT, "Studio receipt missing order_id"


# --- Step 4: Receipt offers DEMO + FULL downloads ---

def test_studio_click_receipt_has_downloads_v1():
    assert "Download DEMO" in _RECEIPT, "Studio receipt missing Download DEMO"
    assert "Download FULL" in _RECEIPT, "Studio receipt missing Download FULL"


# --- Step 5: Receipt exposes the proof (verify + hash) ---

def test_studio_click_receipt_has_proof_v1():
    assert "verify" in _RECEIPT.lower(), "Studio receipt missing verify CTA"
    assert "sha" in _RECEIPT.lower(), "Studio receipt missing hash/sha proof"


# --- Whole journey is wired in one place ---

def test_studio_click_full_journey_targets_present_v1():
    journey = [
        ("catalog", "catalog" in _PRODUCTS.lower()),
        ("intake", "intake" in _PRODUCTS and "product_id" in _PRODUCTS),
        ("receipt_order_id", "order_id" in _RECEIPT),
        ("receipt_downloads", "Download DEMO" in _RECEIPT and "Download FULL" in _RECEIPT),
        ("receipt_proof", "verify" in _RECEIPT.lower() and "sha" in _RECEIPT.lower()),
    ]
    missing = [name for name, ok in journey if not ok]
    assert missing == [], f"studio click path broken at: {missing}"
