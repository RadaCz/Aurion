"""The army unlock card must not say "Build Barracks first" when it stands.

Found live (fresh guest with Barracks Lv 1, militia trained, scout
trainable): the army screen showed "Barracks Lv 1" and working Train
buttons at the top — and, lower down, a card saying "Build Barracks in
the village first. / Barracks unlocks training — build it in the village
interior. / [Build Barracks]". The screen contradicted itself.

Cause: renderArmyLocked() was repurposed (owner decision 2026-07-09,
DECISIONS.md) from a full-screen lock into the ONE shared unlock card for
still-locked units (archer needs Barracks 2 / research) — but kept the
original pre-barracks copy. With a barracks standing, the honest message
is "upgrade it", not "build it".

Static-source contract + i18n keys, matching the codebase convention.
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


def test_unlock_card_branches_on_barracks_level():
    body = _fn_body(_read("js/army.js"), "function renderArmyLocked()")
    assert "barracks" in body, (
        "renderArmyLocked must read the barracks level — with a barracks "
        'standing, "Build Barracks in the village first" contradicts the '
        "same screen's own roster header"
    )
    assert "army.upgradeBarracksTitle" in body, (
        "with barracks >= 1 the card must use the upgrade copy "
        "(army.upgradeBarracksTitle), not the build-first copy"
    )


def test_upgrade_copy_keys_exist_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("army.upgradeBarracksTitle", "army.upgradeBarracksHint", "army.upgradeBarracksCta"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
