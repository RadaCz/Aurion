"""Village defense state (threat slice 2).

The village shows how many units are home to defend + the wall level, and warns
when the army is away on a raid (exposed). Reads existing status (troops, wall,
outbound marches). Static source + i18n contract (aurion_web/).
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


def test_defense_state_reads_troops_wall_and_away():
    src = _read("js/village.js")
    assert "function villageDefenseState" in src
    body = _fn_body(src, "function villageDefenseState")
    assert "troops" in body           # home defenders
    assert "wall" in body             # wall level
    assert "away" in body             # army-away vulnerability
    assert "isHostileTravel" in body  # an incoming enemy is not our army leaving


def test_command_bar_renders_defense_chip():
    src = _read("js/village.js")
    body = _fn_body(src, "function renderVillageCommandBar")
    assert "villageDefenseState" in body
    assert 'data-testid="vcb-defense"' in body
    assert "village.defenders" in body and "village.wallLevel" in body
    # vulnerability marker when the army is out
    assert 'data-testid="vcb-vulnerable"' in body
    assert "village.vulnerable" in body


def test_defense_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("village.defenders", "village.wallLevel", "village.vulnerable"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
