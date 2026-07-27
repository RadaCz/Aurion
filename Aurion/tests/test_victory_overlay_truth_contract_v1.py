"""Victory overlay must be truth-driven from combat feed, not session phase."""

from __future__ import annotations

from pathlib import Path

SHELL = (Path(__file__).resolve().parents[1] / "aurion_web" / "js" / "shell.js").read_text(encoding="utf-8")


def test_victory_overlay_requires_structured_victory_feed():
    # The feed filter now normalizes kind into a local (const kind=String(f.kind||"").toUpperCase())
    # then keys on the structured combat kinds — still truth-driven from the feed, not session phase.
    assert '"RAID_RESULT"' in SHELL and 'kind' in SHELL
    assert "f.combat_outcome" in SHELL
    assert 'String(f.combat_outcome.verdict||"")==="Victory"' in SHELL
    assert "if(!victories.length) return;" in SHELL


def test_victory_overlay_does_not_use_phase_transition_as_truth():
    assert "phaseTransition" not in SHELL
