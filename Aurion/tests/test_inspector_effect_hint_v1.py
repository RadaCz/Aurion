"""Village inspector per-building effect hint (village.js inspectorEffectHint).

Locks the per-field "+N wood/tick"-style production hint shown when a player
inspects a field building slot, and the warehouse/barracks/hq hints alongside it.
A prior bug here leaked a literal "{n}" token and an English resource name
instead of the localized value (see village.js:69-70 comment) — this test
guards against that regression recurring silently.

Static source + i18n contract (aurion_web/), no runtime harness needed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"

# id -> resource key mapping the function must honor (Travian-style 1 field = 1 resource).
_FIELD_RESOURCE_MAP = {
    "lumberyard": "wood",
    "clay_pit": "clay",
    "iron_mine": "iron",
    "crop_field": "food",
    "farm": "food",
}


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _fn_body(src: str, header: str) -> str:
    i = src.index(header)
    start = src.index("{", i)
    depth = 0
    for j in range(start, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[start : j + 1]
    raise AssertionError(f"unbalanced braces after {header!r}")


def test_inspector_effect_hint_function_exists():
    src = _read("js/village.js")
    assert "function inspectorEffectHint(id, lv, eff)" in src


def test_field_hint_reads_estimated_production_and_all_resource_keys():
    src = _read("js/village.js")
    body = _fn_body(src, "function inspectorEffectHint(id, lv, eff)")
    assert "eff.estimated_base_production_per_tick" in body
    for building, resource in _FIELD_RESOURCE_MAP.items():
        # the id->resource mapping literal must be present verbatim so a future
        # refactor cannot silently drop a field type from the hint.
        assert f"{building}:\"{resource}\"" in body.replace(" ", ""), (
            f"missing {building}->{resource} mapping in inspectorEffectHint"
        )


def test_field_hint_uses_localized_template_not_raw_interpolation():
    src = _read("js/village.js")
    body = _fn_body(src, "function inspectorEffectHint(id, lv, eff)")
    # regression guard: must render via i18n t(...) with {n} and {res} params,
    # never a raw template-literal interpolation of prod[k] into text.
    assert 't("village.effectProd"' in body
    assert "n:prod[k]" in body.replace(" ", "")
    assert "res:resName(k)" in body.replace(" ", "")
    assert "`+${prod[k]}" not in body


def test_non_field_buildings_get_their_own_hint():
    src = _read("js/village.js")
    body = _fn_body(src, "function inspectorEffectHint(id, lv, eff)")
    assert 't("village.effectCap"' in body and "eff.resource_cap" in body
    assert 't("village.effectBarracks"' in body
    assert 't("village.effectHq"' in body


def test_effect_hint_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("village.effectProd", "village.effectCap", "village.effectBarracks", "village.effectHq"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
    # the production template must carry both params — a bare string here is
    # exactly the historical bug (literal "{n}" leaking to players).
    assert "{n}" in en.split('"village.effectProd"')[1].split("\n")[0]
    assert "{res}" in en.split('"village.effectProd"')[1].split("\n")[0]
