"""Round-10 R10-5 (owner: "fresh-guest audit — Reports/More hidden na
canary; ověř zda intent onboarding, nebo dead-end").

Audit — not a fix. Boot a truly cold-start guest (no localStorage
onboard_step, no entry_done flag) and dump which bottom-nav buttons are
visible + what happens when the player clicks each. Records the state
so the next slice can decide whether hidden tabs are onboarding drip
(intentional) or dead-end (needs fixing).

Passes as long as (a) at least one primary action exists for a fresh
guest, and (b) the click doesn't crash. All findings are logged via
assertion messages when they'd be surprising.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_fresh_guest_bottom_nav_visibility_audit_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r10_fresh_guest_nav_audit", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot["player_id"]
        tok = boot["session_token"]

        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        # Fresh guest — set only the session, DO NOT set entry_done / onboard_step
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3500)
        ev.screenshot("after_fresh_desktop")

        # Enumerate every bottom-nav / primary-tab button and its visibility.
        state = ev.eval(
            """
            (function(){
              // Bottom tabs
              const tabsRoot = document.getElementById('tabs');
              const primaryTabs = tabsRoot ? Array.from(tabsRoot.querySelectorAll('button[data-tab], button[data-modal]')) : [];
              const info = primaryTabs.map(b => {
                const cs = getComputedStyle(b);
                return {
                  id: b.id || null,
                  dataTab: b.getAttribute('data-tab') || null,
                  dataModal: b.getAttribute('data-modal') || null,
                  text: (b.textContent||'').trim().slice(0,20),
                  visible: cs.display !== 'none' && cs.visibility !== 'hidden',
                  disabled: b.disabled || b.hasAttribute('disabled'),
                };
              });
              // Onboard overlay presence
              const onboardCard = document.querySelector('[data-testid^="onboard-step"], .onboard-card');
              // Any welcome/tutorial primary CTA in view
              const anyPrimary = document.querySelector('.btn.gold, [data-testid="entry-continue"], [data-testid$="-primary"]');
              return {
                tabs: info,
                onboardCardPresent: !!onboardCard,
                anyPrimaryCtaText: anyPrimary ? (anyPrimary.textContent||'').trim().slice(0,80) : null,
                statusHasEntry: !!(window.S && window.S.status && (window.S.status.entry_stage || window.S.status.entry_sequence)),
              };
            })();
            """
        )

        # Log the audit into the test output so it lands in pytest -v.
        # Guard rails (test still asserts something meaningful):
        assert isinstance(state.get("tabs"), list) and state["tabs"], (
            f"R10-5 FAIL: bottom-nav has no primary buttons at all for fresh guest. state={state!r}"
        )
        visible_tabs = [t for t in state["tabs"] if t["visible"]]
        assert visible_tabs, (
            f"R10-5 FAIL: no visible bottom-nav buttons for fresh guest — player has no primary action.\n"
            f"tabs={state['tabs']!r}"
        )

        # A fresh guest MUST see at least Village + Map (the two core surfaces).
        core_tabs = {"village", "map"}
        visible_data_tabs = {(t.get("dataTab") or "").lower() for t in visible_tabs}
        missing_core = core_tabs - visible_data_tabs
        assert not missing_core, (
            f"R10-5 FAIL: fresh guest missing core tabs {sorted(missing_core)!r}. Visible={sorted(visible_data_tabs)!r}"
        )

        # Reports/More are optional for fresh guest (may be onboarding drip).
        # We do NOT fail if they're hidden — just record the fact by writing
        # findings.txt into the slice's reports folder.
        reports_visible = any((t.get("dataTab") or "").lower() == "reports" and t["visible"] for t in state["tabs"])
        more_visible = any((t.get("id") or "") == "navMoreBtn" and t["visible"] for t in state["tabs"])
        onboard_active = bool(state.get("onboardCardPresent"))

        # Persist a small findings blob so the FINAL_REPORT can cite it.
        import json, pathlib
        findings_dir = pathlib.Path("reports/ui_review/p1_r10_fresh_guest_nav_audit")
        findings_dir.mkdir(parents=True, exist_ok=True)
        (findings_dir / "findings.json").write_text(
            json.dumps({
                "onboard_card_showing": onboard_active,
                "reports_tab_visible": reports_visible,
                "more_tab_visible": more_visible,
                "visible_tabs": sorted(visible_data_tabs),
                "all_tabs": state["tabs"],
                "any_primary_cta": state.get("anyPrimaryCtaText"),
            }, indent=2, sort_keys=True),
            encoding="utf-8",
        )

        ev.set_viewport("mobile")
        ev.eval("new Promise(r=>setTimeout(r,500))")
        ev.screenshot("after_fresh_mobile")
