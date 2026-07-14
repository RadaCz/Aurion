"""Round-10 R10-6 free-audit slice (CLAUDE.md §0 loop). After the first-run
"Got it" dismisses, what does the player see? Is there a clear next
action, or a blank slate?

This test walks a fresh guest through: land on Village, dismiss onboard
overlay, then enumerate every visible primary/secondary CTA + any
"next action" hint. Persists findings so the FINAL_REPORT can cite
whatever surfaces feel weak.

Not asserting a specific UI shape — just proving (a) after dismiss the
game doesn't go blank, (b) there IS at least one prominent next-action
signal (badge, chip, glow, or textured highlight).
"""

from __future__ import annotations

import json
import pathlib
import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_post_onboard_next_action_is_visible_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r10_post_onboard_next_action", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot["player_id"]
        tok = boot["session_token"]

        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3500)
        ev.screenshot("before_dismiss")

        # Dismiss the first-run overlay if present.
        dismissed = ev.eval(
            """
            (function(){
              const card = document.querySelector('[data-testid^="onboard-step"], .onboard-card');
              if(!card) return 'no_overlay';
              const btn = card.querySelector('button.btn.gold, button.btn, .onboard-primary');
              if(!btn) return 'overlay_no_btn';
              btn.click();
              return 'dismissed';
            })();
            """
        )
        ev.eval("new Promise(r=>setTimeout(r,900))")
        ev.screenshot("after_dismiss")

        # After dismiss, enumerate what tells the player "do this next"
        state = ev.eval(
            """
            (function(){
              const s = {};
              s.onboardStillOpen = !!document.querySelector('[data-testid^="onboard-step"], .onboard-card');
              // Now panel / next-action chip
              s.nowPanel = !!document.querySelector('[data-testid="now-panel"], .now-panel');
              s.nextActionChip = !!document.querySelector('[data-testid="next-action-chip"], .next-action-chip');
              // Quest rail visible?
              s.questRail = !!document.querySelector('[data-testid="quest-rail"], .quest-rail');
              // Quest button with badge count > 0
              const qBtn = document.getElementById('navQuestsBtn');
              const qBadge = document.getElementById('qBadge');
              s.questBadgeText = qBadge ? (qBadge.textContent||'').trim() : null;
              s.questBtnVisible = qBtn ? (getComputedStyle(qBtn).display !== 'none') : false;
              // Any pulsing / highlighted primary CTA (e.g., quests badge, buildable slot)
              const pulseSelectors = [
                '.pulse', '.glow', '.badge', '.next-action', '[data-testid$="-invite"]',
                '.village-slot.ghost::before',
                '.quest-badge'
              ];
              const anyPulse = document.querySelector('.pulse, .glow, .badge, .next-action, [data-testid$="-invite"]');
              s.anyHighlightPresent = !!anyPulse;
              // Cataloguing: every visible testid at root level
              s.visibleTestids = Array.from(document.querySelectorAll('[data-testid]'))
                .filter(el => {
                  const cs = getComputedStyle(el);
                  return cs.display !== 'none' && cs.visibility !== 'hidden';
                })
                .slice(0,30)
                .map(el => el.getAttribute('data-testid'));
              return s;
            })();
            """
        )

        findings_dir = pathlib.Path("reports/ui_review/p1_r10_post_onboard_next_action")
        findings_dir.mkdir(parents=True, exist_ok=True)
        (findings_dir / "findings.json").write_text(
            json.dumps({"dismissed": dismissed, **state}, indent=2, sort_keys=True),
            encoding="utf-8",
        )

        # Hard assertions — after dismiss, must have (a) not still-open overlay,
        # (b) at least one navigable next-action signal.
        assert dismissed in ("dismissed", "no_overlay"), f"R10-6: dismiss path unexpected: {dismissed!r}"
        assert not state["onboardStillOpen"], "R10-6 FAIL: onboard overlay reopened / stayed open after dismiss"

        next_signals = [
            state.get("nowPanel"),
            state.get("nextActionChip"),
            state.get("questRail"),
            (state.get("questBadgeText") not in (None, "", "0") and state.get("questBtnVisible")),
            state.get("anyHighlightPresent"),
        ]
        assert any(next_signals), (
            f"R10-6 FAIL: post-onboard has NO next-action signal for the player.\n"
            f"state={state!r}"
        )

        ev.set_viewport("mobile")
        ev.eval("new Promise(r=>setTimeout(r,500))")
        ev.screenshot("after_dismiss_mobile")
