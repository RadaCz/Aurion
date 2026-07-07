"""F20 entry flow static wiring: module registered, testids present, i18n complete."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

# NOTE: no `ui` marker — that lane is deselected by default (browser tests only);
# these are static source contracts and must run in the default dev lane.
pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"

ENTRY_TESTIDS = (
    "entry-overlay",
    "entry-step-identity",
    "entry-step-faction",
    "entry-step-doctrine",
    "entry-step-founding",
    "entry-name",
    "entry-faction-grid",
    "entry-doctrine-grid",
    "entry-skip",
    "entry-found",
)

ENTRY_I18N_KEYS = (
    "entry.step", "entry.skip", "entry.next",
    "entry.identityTitle", "entry.factionTitle", "entry.doctrineTitle",
    "entry.foundingTitle", "entry.foundingWhy", "entry.foundingThreat", "entry.foundBtn",
    "entry.faction.humans.name", "entry.faction.ferrogoth.bonus",
    "entry.faction.sylvan.fantasy", "entry.faction.astra.name", "entry.faction.nocturna.bonus",
    "entry.doctrine.shield.name", "entry.doctrine.spear.bonus", "entry.doctrine.wind.fantasy",
    "entry.foundingDoctrine.shield", "entry.foundingDoctrine.spear", "entry.foundingDoctrine.wind",
    "map.missionOutmatched", "map.missionOutmatchedNeed", "map.missionTrainCta",
    "combat.wait", "combat.expectedLosses",
    "combat.losses.low", "combat.losses.medium", "combat.losses.high", "combat.losses.unknown",
)


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_entry_flow_module_exists_and_registered():
    src = _read("js/entry_flow.js")
    html = _read("play.html")
    assert "js/entry_flow.js" in html, "play.html must load the entry flow module"
    for tid in ENTRY_TESTIDS:
        assert tid in src, f"entry_flow.js missing testid {tid}"
    # Boot integration: shell.js runs the flow before founding the first session.
    shell = _read("js/shell.js")
    assert "entryFlowShouldRun" in shell and "runEntryFlow" in shell
    assert "set_default_defense_tactic" in shell, "doctrine must set the default defense tactic"
    # startFreshSession forwards the chosen faction.
    api = _read("js/api.js")
    assert "faction_id" in api and "desired_name" in api


def test_entry_flow_no_inline_onclick_and_no_literals():
    src = _read("js/entry_flow.js")
    assert 'onclick="' not in src, "inline onclick attributes are banned"
    # Player copy must come from i18n (t(...)), not literals in markup.
    for m in re.finditer(r"<span[^>]*>([^<{$]+)</span>", src):
        text = m.group(1).strip()
        assert not re.search(r"[a-z]{3,}\s+[a-z]{3,}", text, re.I), \
            f"literal player copy in entry_flow.js markup: {text!r}"


def test_entry_i18n_keys_exist_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ENTRY_I18N_KEYS:
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
