"""Map mission banner must not recommend scouting with zero scouts at home.

Found live (fresh guest, first map open): the banner said "Next: scout
(5|0) to reveal the NPC camp" with a gold "Scout ->" CTA — clicking it
POSTed /api/game/quick/scout which the backend rejected 400 `no_scouts`
("no scouts at home — train scouts in the Barracks"). The funnel's own
recommended next step led straight into a rejection.

The banner already has one honesty precedent: the `outmatched` branch
(world.js) replaced "scout to reveal" on a revealed camp — its comment
literally says that guidance "was a lie". This extends the same rule to
the zero-scouts case: recommend training first (CTA routes to the Army
tab, which handles both the barracks-locked and unlocked states), and
only offer the direct Scout action when the player actually has a scout.

Static-source contract + i18n keys (established convention for this
banner: see the outmatched branch's own keys).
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


def _banner_body() -> str:
    src = _read("js/world.js")
    return _fn_body(src, "function renderMapMissionBanner()")


def test_mission_banner_checks_scout_availability():
    body = _banner_body()
    assert "noScouts" in body or ".scout" in body, (
        "the mission banner must check the player's scout count before "
        "recommending a scout action — recommending it with zero scouts "
        "leads the player straight into a no_scouts rejection"
    )


def test_mission_banner_routes_to_training_when_no_scouts():
    body = _banner_body()
    assert "map.missionNeedScouts" in body, (
        "with zero scouts the banner lead must say training comes first "
        "(map.missionNeedScouts), mirroring the outmatched-branch precedent"
    )


def test_need_scouts_i18n_keys_exist_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("map.missionNeedScouts", "map.missionTrainScoutCta"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
