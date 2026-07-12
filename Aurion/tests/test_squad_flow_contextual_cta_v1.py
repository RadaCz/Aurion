"""P2.2 squad-flow cleanup (owner-approved, 2026-07-12; see
.agents/fable/PROPOSAL_squad_flow_p2_2.md, approved as A+B).

Two always-visible CTAs competed for the player's eye on the Army screen:
the roster's static "Go to map" button, and the gear drawer's own
Equip/Go-to-battle CTA -- answering two different questions ("send troops
I have?" / "go craft gear first?") without the screen ever sequencing
them. The roster CTA now reads the SAME squad_gear projection the drawer
already uses (squadWsProjection() -> S.status.squad_gear, no new state):
equipped gear -> one dominant "Raid with your squad" CTA; equippable-but-
unequipped gear -> the roster CTA demotes to secondary and a one-line nudge
appears, reusing the existing S._openGearDrawer scroll-to-drawer flag.

Second half: squadWsSquadRow's chip row (already-equipped units) had no
heading distinguishing it from the roster's own "squad" (raid troop
selection) state 40px away -- same word, two different meanings. It now
has its own "Equipped units" heading.

Static-source contract, matching test_army_unlock_card_honest_v1.py's
convention.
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


def test_roster_cta_reads_squad_gear_projection():
    src = _read("js/army.js")
    body = _fn_body(src, "function renderArmy(")
    assert "squadWsProjection" in body, (
        "the roster's send-troops CTA must read the same squad_gear "
        "projection the gear drawer uses (squadWsProjection()), not render "
        "a single static button regardless of gear state"
    )


def test_gear_up_nudge_reuses_existing_drawer_open_flag():
    src = _read("js/army.js")
    body = _fn_body(src, "function renderArmy(")
    assert "squad-gear-up-nudge" in body, "missing the gear-up nudge testid"
    # Must reuse S._openGearDrawer (the existing scroll-to-drawer flag) --
    # no new state introduced for this.
    nudge_i = body.index("squad-gear-up-nudge")
    tail = body[nudge_i : nudge_i + 400]
    assert "_openGearDrawer" in tail, (
        "the nudge must open the drawer via the existing S._openGearDrawer "
        "flag, not invent new state"
    )


def test_equipped_units_row_has_its_own_heading():
    src = _read("js/squad_workshop.js")
    body = _fn_body(src, "function squadWsSquadRow(")
    assert "squad.equippedUnitsHeading" in body, (
        "the equipped-units chip row must carry its own heading distinct "
        "from the roster's unrelated 'squad' (raid troop selection) state"
    )


def test_squad_flow_i18n_keys_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("army.raidWithSquadCta", "army.gearUpNudge", "squad.equippedUnitsHeading"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
