import pathlib


def _read(path: str) -> str:
    return pathlib.Path(path).read_text(encoding="utf-8")


def test_orders_page_exists_and_uses_order_ids_key() -> None:
    p = pathlib.Path("studio/ui/orders.html")
    assert p.is_file(), "orders.html missing"
    txt = _read(str(p))
    assert "aurion.studio.order_ids.v1" in txt
    assert "Receipt link" in txt
    assert "Copy link" in txt


def test_product_and_customer_remember_orders() -> None:
    prod = _read("studio/ui/product.html")
    cust = _read("studio/ui/customer.html")
    # Both pages must use the same storage key
    assert "aurion.studio.order_ids.v1" in prod
    assert "aurion.studio.order_ids.v1" in cust
    # Product flow must persist created orders
    assert "rememberOrderId" in prod
