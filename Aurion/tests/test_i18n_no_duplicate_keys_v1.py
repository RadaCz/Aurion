"""No i18n key may be declared twice in the same locale file.

A JS object literal keeps the LAST value for a duplicated key, so a second
declaration silently overrides the first with no error. This repo shipped exactly
that: a good actionable `reject.no_scouts` ("train scouts in the Barracks first")
was dead because a terser duplicate lower in the file won, and the same happened
to `village.researchActive`. This guard makes the whole class fail loudly. Static.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"
KEY_RE = re.compile(r'^\s*"([^"\\]+)"\s*:')


def _keys(rel: str) -> list[str]:
    out = []
    for line in (WEB / rel).read_text(encoding="utf-8").splitlines():
        m = KEY_RE.match(line)
        if m:
            out.append(m.group(1))
    return out


@pytest.mark.parametrize("rel", ["i18n/en.js", "i18n/cs.js"])
def test_no_duplicate_keys(rel: str):
    keys = _keys(rel)
    dupes = sorted(k for k, n in Counter(keys).items() if n > 1)
    assert not dupes, (
        f"{rel} declares duplicate i18n keys (the later one silently wins): {dupes}"
    )
