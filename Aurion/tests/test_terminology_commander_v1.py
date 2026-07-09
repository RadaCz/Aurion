"""Fáze 1 — one word for the leader (#55) + no dev jargon in player copy (#60).

The UI mixed hero/commander (EN) and hrdina/velitel (cs). Decision: the
majority term wins — commander/velitel everywhere in PLAYER-FACING VALUES.
i18n KEY NAMES and engine identifiers (unit ids, API fields) keep 'hero';
only the displayed strings unify. 'Vertical slice' is dev jargon and must
not label a player-visible widget.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

_PAIR = re.compile(r'^\s*"([^"]+)"\s*:\s*"(.*)",?\s*$')


def _values(path: Path):
    for ln in path.read_text(encoding="utf-8").splitlines():
        m = _PAIR.match(ln)
        if m:
            yield m.group(1), m.group(2)


def test_en_values_say_commander_not_hero():
    bad = [k for k, v in _values(WEB / "i18n" / "en.js")
           if re.search(r"\bhero(es)?\b", v, re.I)]
    assert bad == [], f"EN values still say 'hero': {bad}"


def test_cs_values_say_velitel_not_hrdina():
    bad = [k for k, v in _values(WEB / "i18n" / "cs.js")
           if re.search(r"hrdin", v, re.I)]
    assert bad == [], f"cs values still say 'hrdina': {bad}"


def test_vs_widget_is_not_dev_jargon():
    for f in ("en.js", "cs.js"):
        vals = dict(_values(WEB / "i18n" / f))
        title = vals.get("vs.title", "")
        assert "slice" not in title.lower(), f"{f}: vs.title leaks dev jargon: {title!r}"
