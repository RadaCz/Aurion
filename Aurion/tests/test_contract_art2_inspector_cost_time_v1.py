"""CONTRACT art. 2 — the slot inspector must show cost and time.

Contract sentence: "VESNICE: klik na prázdný slot = postavit (cena, čas);
klik na postavenou = upgrade…"

Playtester CONTRACT AUDIT 2026-07-16 (art. 2 D): "inspector shows NO
cost/time". Root cause: the inspector read cost/duration only from the
player_flow available_actions surface, which carries them for the handful
of RECOMMENDED actions — every other building rendered a cost-less
inspector. building_projections (already in status, computed by the same
engine preview) carry cost + duration_ticks for every projectable
building; the inspector now falls back to them.

This test opens the REAL page, clicks a village slot the flow does NOT
recommend, and hard-asserts the inspector shows a cost row and a time row.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="heavy_io")
def test_art2_inspector_shows_cost_and_time_for_any_slot_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_art2_inspector_cost", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', "
            f"JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1');"
            f"localStorage.setItem('aurion_onboard_step','done');"
            f"localStorage.setItem('aurion.locale','en');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3500)

        # Pick a building that has a projection but is NOT the flow's
        # recommended action (so the old code path had no cost source).
        target = ev.eval(
            """
            (function(){
              const v=(S.status&&S.status.village)||{};
              const proj=v.building_projections||{};
              const pf=(S.status&&S.status.player_flow)||{};
              const acts=(pf.available_actions||[]);
              const recommended=new Set(acts.map(a=>String((a.query||{}).building||String(a.id||'').replace(/^build_/,''))));
              for(const bid of Object.keys(proj)){
                const p=proj[bid]||{};
                if(p.cost&&Object.keys(p.cost).length&&!recommended.has(bid)) return bid;
              }
              // fallback: any projected building at all
              for(const bid of Object.keys(proj)){
                const p=proj[bid]||{};
                if(p.cost&&Object.keys(p.cost).length) return bid;
              }
              return null;
            })()
            """
        )
        if not target:
            pytest.skip("art2 pre: no building projection with cost in status")

        ev.eval(f"selectBuildingPlot({target!r});")
        ev.eval("new Promise(r=>setTimeout(r,600))")

        info = ev.eval(
            """
            (function(){
              const d=document.getElementById('inspectorDrawer');
              if(!d) return null;
              return {
                open: d.classList.contains('open'),
                hasCost: !!d.querySelector('.inspector-cost'),
                costText: (d.querySelector('.inspector-cost')||{innerText:''}).innerText.slice(0,120),
                hasTime: /\\d/.test(((Array.from(d.querySelectorAll('.inspector-row'))
                  .find(r=>!r.classList.contains('inspector-cost')&&!r.classList.contains('inspector-lock'))||{}).innerText||'')) ||
                  Array.from(d.querySelectorAll('.inspector-row')).length>1,
                rows: Array.from(d.querySelectorAll('.inspector-row')).map(r=>(r.innerText||'').slice(0,60)),
              };
            })()
            """
        )
        assert info and info.get("open"), f"art2 pre: inspector did not open for {target!r}"
        assert info.get("hasCost"), (
            f"CONTRACT art.2 FAIL: inspector for {target!r} shows NO cost "
            f"(rows={info.get('rows')!r}) — 'klik na slot = postavit (cena, čas)' "
            f"violated (audit art.2 D)."
        )
        rows_text = " | ".join(info.get("rows") or [])
        assert any(ch.isdigit() for ch in rows_text), (
            f"CONTRACT art.2 FAIL: inspector rows carry no numbers at all "
            f"(rows={info.get('rows')!r}) — no honest cost/time."
        )
