"""B7 side-finding #1 (playtest 2026-07-26): the post-raid battle-replay modal (and the attack /
dungeon-raid modals) are `.combat-modal-overlay` elements at z-index:8700 — above the taskmaster
(z-index:25/45). While one is open the guided gold CTA rendered VISIBLE but pointer-dead behind it;
a real player read the dead button as broken until they pressed Close.

Contract (single_primary_cta): the guided CTA must STAND DOWN under a blocking overlay. hasBlockingOverlay()
gates both the taskmaster dock (taskmaster_dock.js) and the next-action chip (next_action_chip.js), so
covering the combat/replay overlay there makes the CTA recede under it instead of rendering dead.
"""

from __future__ import annotations

from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "aurion_web"
CHIP = (WEB / "js" / "next_action_chip.js").read_text(encoding="utf-8")
COMBAT = (WEB / "js" / "combat.js").read_text(encoding="utf-8")


def _fn(src: str, name: str) -> str:
    i = src.index("function " + name)
    j = src.find("\nfunction ", i + 1)
    return src[i:(j if j != -1 else len(src))]


def test_has_blocking_overlay_covers_open_combat_modal():
    fn = _fn(CHIP, "hasBlockingOverlay")
    assert "combat-modal-overlay" in fn, (
        "hasBlockingOverlay must treat an open .combat-modal-overlay (battle replay / attack / dungeon) "
        "as blocking so the guided CTA stands down under it instead of rendering dead behind it"
    )
    # It must gate on VISIBILITY (display !== none), not merely the element existing in the DOM
    # (these overlays are created up-front with display:none and shown on demand).
    assert "display" in fn, (
        "the combat-overlay check must test computed display (open vs the pre-created display:none shell)"
    )


def test_replay_overlay_is_a_combat_modal_overlay():
    # The guard above only works if the replay overlay actually carries the combat-modal-overlay class.
    assert 'className="combat-modal-overlay replay-modal-overlay"' in COMBAT or \
           "combat-modal-overlay replay-modal-overlay" in COMBAT, (
        "the replay overlay must carry the .combat-modal-overlay class hasBlockingOverlay keys on"
    )
