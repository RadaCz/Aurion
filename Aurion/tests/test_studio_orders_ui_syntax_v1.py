import os


def test_orders_ui_does_not_contain_unescaped_style_attribute_in_double_quoted_string() -> None:
    """Guard against the classic JS string break: style="..." inside a double-quoted string literal."""

    p = os.path.join(os.path.dirname(__file__), "..", "studio", "ui", "orders.html")
    p = os.path.normpath(p)
    assert os.path.isfile(p)

    txt = open(p, "r", encoding="utf-8").read()

    # The broken pattern looked like:
    #   mid.innerHTML = "manifest_sha256: <span style="color:...">" + shaShort + "</span>";
    assert 'mid.innerHTML = "manifest_sha256:' not in txt
    assert 'mid.innerHTML = "manifest_sha256: <span style=' not in txt

    # Expect the safe template literal form to exist.
    assert "mid.innerHTML = `manifest_sha256:" in txt
