"""Active orders outrank optional rewards (UI audit P0 #5 + #44).

Two decisions locked here:
1. `claim_reward` never becomes the gold primary CTA while any OTHER enabled
   strategic action (with an api) is available — rewards are optional, the
   loop (build/train/scout/raid) is the game. The claim stays reachable as a
   small secondary link on the task card.
2. An empty Active Orders panel is a call to action, not a shrug: it offers
   Build / Train / Scout entries instead of only "everything's idle".
Static contracts (house style for aurion_web modules).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_flow_primary_demotes_claim_when_strategic_action_exists():
    shell = _read("js/shell.js")
    body = shell.split("function flowPrimaryAction")[1][:900]
    # the audit rule: any enabled non-claim action with an api outranks
    # claim_reward in EVERY phase, not just the phaseSkipsClaimReward list
    flat = body.replace(" ", "")
    assert 'a.id!=="claim_reward"&&a.enabled!==false&&a.api' in flat, \
        "flowPrimaryAction must demote claim whenever a strategic action exists"
    assert "a.primary||a.recommended" in body  # taskmaster-authority contract preserved


def test_claim_secondary_link_is_live_not_dead_code():
    task = _read("js/taskmaster_dock.js")
    fn = task.split("function taskmasterShouldShowClaimSecondary")[1]
    fn = fn[:fn.index("}")]
    assert "return false" != fn.strip().splitlines()[-1].strip().rstrip(";"), \
        "claim-secondary must not be hardcoded off"
    assert "claimAct.id" in fn and "effective.id" in fn


def test_claim_link_not_suppressed_by_strategic_primary():
    task = _read("js/taskmaster_dock.js")
    # the old suppressor hid the claim link exactly when a strategic CTA existed
    assert '&&!(effective&&effective.id!=="claim_reward"&&effective.api)' not in task.replace(" ", "")


def test_active_orders_empty_state_offers_actions():
    src = _read("js/active_orders.js")
    for action in ("ao-start-build", "ao-start-train", "ao-start-scout"):
        assert action in src, f"empty state must offer {action}"
    assert "switchTab" in src


def test_active_orders_empty_i18n_keys_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("orders.emptyLead", "orders.startBuild", "orders.startTrain", "orders.startScout"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
