"""Studio money-path: every catalog product's templates must exist in the template registry,
and the flagship custom_ai_v1 product must resolve to an orderable template.

Before the fix, `custom_ai_v1` (in studio/catalog_v1.json) declared `allowed_templates: ["custom_ai"]`
but `custom_ai` was only in studio.generators.GENERATORS — NOT in studio.catalog.template_ids() — so
`POST /intake product_id=custom_ai_v1` returned 400 unknown_template (the product was in the window but
the checkout couldn't sell it).
"""

from studio.catalog import template_ids
from studio.catalog_v1 import load_product_catalog_v1
from studio.generators import GENERATORS


def _products():
    cat = load_product_catalog_v1()
    prods = cat.get("products") or cat.get("items") or []
    return list(prods.values()) if isinstance(prods, dict) else list(prods)


def test_every_product_template_is_in_the_registry():
    tids = set(template_ids())
    missing = [(p.get("id"), t) for p in _products() for t in (p.get("allowed_templates") or []) if t not in tids]
    assert not missing, f"products reference templates missing from catalog.template_ids(): {missing}"


def test_every_catalog_template_has_a_generator():
    # A template you can order must be buildable.
    missing = [t for t in template_ids() if t not in GENERATORS]
    assert not missing, f"catalog templates without a generator: {missing}"


def test_custom_ai_is_orderable():
    assert "custom_ai" in template_ids(), "custom_ai must be an orderable catalog template"
    assert "custom_ai" in GENERATORS, "custom_ai must have a generator (AI gen + scaffold fallback)"
    # the flagship product resolves to it
    allowed = next((p.get("allowed_templates") for p in _products() if p.get("id") == "custom_ai_v1"), None)
    assert allowed and "custom_ai" in allowed
