"""Squad workshop gear tier-chip guards (2026-07-13 visibility-of-depth arc).

Owner directive: existing depth reads flat. The server's squad_gear
projection ships `available_gear[].tier` (server-truth from
squad_gear_projection_v1.py) but the workshop row rendered gear as a
uniform strip — no visible sense of "T1 basic vs. T2 mid vs. T3 elite".

Fix: colour-typed tier chip on every gear row (T1 green, T2 blue,
T3 gold), same colour-typed grammar the army roster and expedition
tiers already use.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_WS_JS = ROOT / "aurion_web" / "js" / "squad_workshop.js"
_PLAY_CSS = ROOT / "aurion_web" / "play.css"
_EN = ROOT / "aurion_web" / "i18n" / "en.js"
_CS = ROOT / "aurion_web" / "i18n" / "cs.js"


def test_squad_ws_tier_chip_helper_exists_v1() -> None:
    src = _WS_JS.read_text(encoding="utf-8")
    assert "function squadWsTierChip(" in src, "squadWsTierChip helper missing in squad_workshop.js"


def test_squad_ws_tier_chip_wired_in_gear_row_v1() -> None:
    src = _WS_JS.read_text(encoding="utf-8")
    assert "squadWsTierChip(gear" in src, "squadWsTierChip must be called from squadWsGearRow"


def test_squad_ws_tier_i18n_keys_present_en_cs_v1() -> None:
    en = _EN.read_text(encoding="utf-8")
    cs = _CS.read_text(encoding="utf-8")
    assert '"squad.tierLabel"' in en, "existing tier label key stays"
    assert '"squad.tierLabel"' in cs


def test_squad_ws_tier_css_defined_v1() -> None:
    css = _PLAY_CSS.read_text(encoding="utf-8")
    assert ".squad-ws-tier-chip" in css, "base .squad-ws-tier-chip missing"
    for cls in (
        ".squad-ws-tier-chip-t1",
        ".squad-ws-tier-chip-t2",
        ".squad-ws-tier-chip-t3",
    ):
        assert cls in css, f"CSS class {cls} missing — badge would render unstyled"


def test_squad_ws_tier_helper_uses_i18n_not_literals_v1() -> None:
    src = _WS_JS.read_text(encoding="utf-8")
    start = src.find("function squadWsTierChip(")
    end = src.find("\nfunction ", start + 1)
    body = src[start:end]
    for literal in ('"T1"', '"T2"', '"T3"', '"TIER"'):
        assert literal not in body, f"literal {literal!r} in helper — copy must come from i18n"
