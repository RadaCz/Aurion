"""Equip -> identity readability (craft slice / fáze 3).

Equipping villagers with gear must clearly read as "N villagers become <figurine>
<unit type> · strength before -> after (tier T)". Surface-only over the existing
EQUIP_VILLAGERS preview — no new mechanic.

Static source + i18n contract (aurion_web/).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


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


def test_preview_shows_resulting_unit_figurine():
    src = _read("js/squad_workshop.js")
    body = _fn_body(src, "function squadWsPreviewBox")
    # the resulting unit is drawn as a real figurine (napojení na figurky)
    assert "unitFigurineHtml" in body
    assert 'squad-ws-result-fig' in body


def test_preview_shows_before_after_strength_and_tier():
    src = _read("js/squad_workshop.js")
    body = _fn_body(src, "function squadWsPreviewBox")
    # strength before -> after, and the gear tier (tier = síla)
    assert "squad.strengthBeforeAfter" in body
    assert 'squad-ws-strength' in body
    assert "squad.tierLabel" in body or "tier" in body.lower()
    # a helper derives the tier from the unitgear/unit id
    assert "function squadGearTier" in src


def test_equip_identity_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("squad.strengthBeforeAfter", "squad.tierLabel"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
