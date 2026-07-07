"""GPR Commit A: combat report = game outcome first, replay primary, proof second-layer."""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_combat_report_promotes_replay_over_next_action():
    src = _read("js/reports.js")
    # Combat cards render a replay slot inside the CTA row + a secondary slot.
    assert "report-cta-combat" in src
    assert "report-secondary-cta" in src
    # When the replay exists, the next action is demoted from gold (single gold CTA).
    assert 'nextBtn.classList.remove("gold")' in src
    # Graceful degrade: demotion happens ONLY inside the replay-found branch.
    assert "replayButtonHtml(rid)" in src


def test_timeline_items_carry_no_forensic_details():
    src = _read("js/reports.js")
    assert "report-timeline-detail" not in src, \
        "per-item <details> proof must not return to the history timeline"
    # The single collapsed proof block on the main card stays (data, not deleted).
    assert "report-proof" in src and "reportProofHtml" in src


def test_replay_step_list_is_collapsed_record():
    src = _read("js/combat.js")
    assert 'data-testid="replay-record"' in src
    assert "combat.replayRecord" in src
    # The record wraps the step list USAGE in the modal template (battlefield
    # stays the primary layer; the function definition earlier doesn't count).
    i_details = src.index('data-testid="replay-record"')
    i_steps = src.index("${renderReplayStepList(view)}")
    assert i_details < i_steps, "step list must render inside the collapsed record"


def test_record_and_replay_copy_localized():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("combat.replayRecord", "combat.watchReplay", "reports.proofTitle",
                "combat.replayResult", "reports.subtitle", "marches.empty",
                "map.filterOwned", "map.filterFog"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
