"""i18n EN ↔ CS mirror guard (2026-07-14 arch guard).

CLAUDE.md rule: "English is SSOT for player copy — keys in
`aurion_web/i18n/en.js`, mirrored in `cs.js`. No literals in JS,
no Czech asserted in tests."

Currently 1615 keys in each file, mirror is perfect. This guard enforces
that any future EN addition must ship a CS mirror in the same commit —
otherwise the guard is red and the commit can't land clean.

Prevents a real bug shape: a slice adds `t("new.key")` in JS and the
matching EN definition, forgets CS. A Czech player then sees either the
raw key string or the English fallback depending on the i18n hydration
path. Both are bugs.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_EN = ROOT / "aurion_web" / "i18n" / "en.js"
_CS = ROOT / "aurion_web" / "i18n" / "cs.js"


def _keys(path: Path) -> set[str]:
    src = path.read_text(encoding="utf-8")
    return set(re.findall(r'"([a-z][a-zA-Z0-9_.]+)"\s*:', src))


def test_en_has_cs_mirror_v1() -> None:
    """Every EN key must have a CS mirror."""
    en = _keys(_EN)
    cs = _keys(_CS)
    missing_cs = sorted(en - cs)
    assert not missing_cs, (
        f"{len(missing_cs)} EN keys have no CS mirror — Czech players would see "
        f"the raw key string:\n  " + "\n  ".join(missing_cs[:20])
    )


def test_cs_has_en_key_v1() -> None:
    """Every CS key must have an EN definition (EN is SSOT — no orphan
    CS-only keys)."""
    en = _keys(_EN)
    cs = _keys(_CS)
    missing_en = sorted(cs - en)
    assert not missing_en, (
        f"{len(missing_en)} CS keys have no EN definition (EN is SSOT):\n  "
        + "\n  ".join(missing_en[:20])
    )


def test_key_count_reasonable_v1() -> None:
    """Sanity — regression check against 'i18n file got truncated'."""
    en = _keys(_EN)
    cs = _keys(_CS)
    assert len(en) >= 1000, f"EN key count dropped to {len(en)} — accidental truncation?"
    assert len(cs) >= 1000, f"CS key count dropped to {len(cs)} — accidental truncation?"
    # Keep them in the same ballpark; more than 20 keys drift is a code smell.
    assert abs(len(en) - len(cs)) <= 20, (
        f"EN and CS key counts drifted: {len(en)} vs {len(cs)}"
    )
