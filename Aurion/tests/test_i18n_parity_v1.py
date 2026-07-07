"""i18n parity guard: Czech mode must never render raw keys.

English is the SSOT for player copy; cs.js must mirror EVERY key (and carry no
orphans), otherwise t() returns the raw key in the Czech UI — the strongest
"prototype" signal the presentation reset removes.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web" / "i18n"
_KEY_RE = re.compile(r'"([a-zA-Z0-9_.]+)"\s*:\s*"(?:[^"\\]|\\.)*"')


def _keys(fname: str) -> set:
    return set(_KEY_RE.findall((WEB / fname).read_text(encoding="utf-8")))


def test_cs_has_every_en_key():
    en, cs = _keys("en.js"), _keys("cs.js")
    missing = sorted(en - cs)
    assert not missing, f"cs.js missing {len(missing)} keys (raw keys leak in Czech UI): {missing}"


def test_en_has_every_cs_key():
    en, cs = _keys("en.js"), _keys("cs.js")
    orphans = sorted(cs - en)
    assert not orphans, f"cs.js has {len(orphans)} orphan keys not in the EN SSOT: {orphans}"
