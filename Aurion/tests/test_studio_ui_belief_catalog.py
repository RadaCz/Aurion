import os


def _read(rel_path: str) -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.abspath(os.path.join(here, os.pardir))
    p = os.path.join(root, rel_path)
    with open(p, 'r', encoding='utf-8') as f:
        return f.read()


def test_studio_index_has_featured_catalog_cards():
    html = _read('studio/ui/index.html')
    assert 'id="featured_card"' in html
    assert 'id="featured_grid"' in html
    # Contract: featured cards must link into One-Product with template_id.
    assert '/ui/product.html?template_id=' in html
    # Contract: UI must respect server-provided featured_template_id.
    assert 'featured_template_id' in html


def test_studio_product_supports_deeplink_order_and_template():
    html = _read('studio/ui/product.html')
    assert "template_id" in html and "order_id" in html
    assert "u.searchParams.get('template_id')" in html
    assert "u.searchParams.get('order_id')" in html
    assert "loadOrderDeepLink" in html
    # Contract: One-Product default template selection must use featured_template_id from /catalog.
    assert 'j.featured_template_id' in html
