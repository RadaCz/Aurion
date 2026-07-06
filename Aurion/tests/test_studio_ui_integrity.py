import re
from pathlib import Path

def _read(rel: str) -> str:
    p = Path(__file__).resolve().parents[1] / rel
    return p.read_text(encoding="utf-8")

def test_studio_product_ui_script_not_corrupted():
    html = _read("studio/ui/product.html")
    assert "<script>" in html and "</script>" in html

    # The previous corruption pattern was: function out(...) { ... function setReceipt(...  (missing brace)
    # This test locks the contract: out() must close before setReceipt() begins.
    m_out = re.search(r"function\s+out\s*\(.*?\)\s*\{", html)
    m_receipt = re.search(r"function\s+setReceipt\s*\(", html)
    assert m_out is not None
    assert m_receipt is not None
    assert m_out.start() < m_receipt.start()

    segment = html[m_out.start():m_receipt.start()]
    assert "function setReceipt" not in segment

def test_studio_product_ui_receipt_shows_trust_fields():
    html = _read("studio/ui/product.html")
    # Trust artifact fields rendered into receipt JSON
    assert "manifest_sha256" in html
    assert "latest_deliverable_demo" in html
    assert "latest_deliverable_full" in html
