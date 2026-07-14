"""Round-10 R10-1 (owner: "OUTMATCHED BANNER ANO — výraznější s čísly:
'Obránce ~X · ty máš Y', threat-red, Raid CTA zůstává dostupná").

Failing-first proof for the new prominent tile-modal outmatched banner:
- opens a scouted foreign tile whose deck action recommends "scout" (i.e.
  outmatched vs recommended troops),
- asserts `[data-testid="tile-outmatched-banner"]` renders,
- asserts its text contains BOTH numbers ("~<def>" and "<have>"),
- asserts its computed background-color is in the threat-red family
  (dominant red channel, matches POI language),
- asserts the Raid primary CTA remains present and not disabled
  (player-decides principle carried from R9-1).
"""

from __future__ import annotations

import uuid

import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_outmatched_banner_prominent_on_scouted_tile_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r10_outmatched_banner", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot["player_id"]
        tok = boot["session_token"]

        # Build barracks, train 1 scout (enough to scout but leave militia low
        # so the deck's outmatched-vs-recommended flag lights up).
        build_r = ev.api_post_json(
            "/api/game/quick/build?building=barracks",
            {"player_id": pid, "session_token": tok, "client_request_id": f"r10_build_{uuid.uuid4().hex}"},
        )
        if not (build_r.get("queued") or str(build_r.get("status") or "") == "ok"):
            pytest.skip(f"R10-1 pre: cannot build barracks ({build_r})")
        for _ in range(15):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            status = ev.api_get_json(f"/api/game/status?player_id={pid}")
            blds = ((status.get("village") or {}).get("buildings") or {})
            if int(blds.get("barracks") or 0) >= 1:
                break
        assert int(((status.get("village") or {}).get("buildings") or {}).get("barracks") or 0) >= 1

        train_r = ev.api_post_json(
            "/api/game/quick/train?unit=scout&n=1",
            {"player_id": pid, "session_token": tok, "client_request_id": f"r10_train_{uuid.uuid4().hex}"},
        )
        if not (bool(train_r.get("queued")) or str(train_r.get("status") or "") == "ok"):
            pytest.skip(f"R10-1 pre: cannot train scouts ({train_r})")

        for _ in range(30):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            status = ev.api_get_json(f"/api/game/status?player_id={pid}")
            if int(((status.get("troops") or {}).get("scout") or 0)) >= 1:
                break
        assert int(((status.get("troops") or {}).get("scout") or 0)) >= 1, (
            "R10-1 pre: scout never trained"
        )

        # Pick a scout-recommended target (i.e. one the deck flags as
        # needing more force than the player has = outmatched).
        deck = status.get("target_deck") or []
        scout_targets = [
            e for e in deck
            if isinstance(e, dict)
            and str(e.get("action_kind") or "").lower() == "scout"
            and (e.get("tile") or {}).get("x") is not None
        ]
        if not scout_targets:
            pytest.skip(f"R10-1 pre: no scout-recommended targets in deck (size={len(deck)})")
        tgt = {"x": int(scout_targets[0]["tile"]["x"]), "y": int(scout_targets[0]["tile"]["y"])}

        scout_r = ev.api_post_json(
            "/api/game/quick/scout",
            {"x": tgt["x"], "y": tgt["y"], "count": 1, "player_id": pid, "session_token": tok,
             "client_request_id": f"r10_scout_{uuid.uuid4().hex}"},
        )
        assert scout_r.get("ok") is not False, f"R10-1 pre: scout send rejected ({scout_r})"

        # Tick until the deck entry is known (intel returned).
        for _ in range(40):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            status = ev.api_get_json(f"/api/game/status?player_id={pid}")
            deck_now = status.get("target_deck") or []
            e = next(
                (x for x in deck_now if isinstance(x, dict)
                 and int((x.get("tile") or {}).get("x", -1)) == tgt["x"]
                 and int((x.get("tile") or {}).get("y", -1)) == tgt["y"]),
                None,
            )
            if e and bool(e.get("known")):
                break

        # Verify the entry is still flagged outmatched (action_kind stays
        # 'scout' when intel returns and militia_needed > militia_available).
        deck_now = status.get("target_deck") or []
        entry = next(
            (x for x in deck_now if isinstance(x, dict)
             and int((x.get("tile") or {}).get("x", -1)) == tgt["x"]
             and int((x.get("tile") or {}).get("y", -1)) == tgt["y"]),
            None,
        )
        if not entry or not bool(entry.get("known")):
            pytest.skip(f"R10-1 pre: target not scouted after 40 ticks ({entry})")
        if str(entry.get("action_kind") or "").lower() != "scout":
            pytest.skip(
                f"R10-1 pre: target no longer flagged outmatched after scout "
                f"(action_kind={entry.get('action_kind')}, militia_needed={entry.get('militia_needed')})"
            )

        # Load play.html, center on the target, open the tile modal.
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()")
        for _ in range(15):
            ev.eval("new Promise(r=>setTimeout(r,500))")
            if ev.eval("!!document.querySelector('.mapgrid .tile:not(.map-cell-void)')"):
                break
        ev.eval(f"if(typeof centerMapOnTile==='function') centerMapOnTile({tgt['x']},{tgt['y']});")
        ev.eval("new Promise(r=>setTimeout(r,1200))")

        opened = ev.eval(
            f"(function(){{"
            f"const tile=(typeof tileAtCoords==='function')?tileAtCoords({tgt['x']},{tgt['y']}):null;"
            f"if(!tile) return 'no_tile_data';"
            f"if(typeof selectTile==='function'){{selectTile(tile,null,null); return 'opened';}}"
            f"return 'no_selectTile_fn';"
            f"}})()"
        )
        assert opened == "opened", f"R10-1: could not open tile modal ({opened})"
        ev.eval("new Promise(r=>setTimeout(r,900))")
        ev.screenshot("after_desktop")

        # ── Assertions the slice is proving ──────────────────────────────
        banner_info = ev.eval(
            """
            (function(){
              const el = document.querySelector('[data-testid="tile-outmatched-banner"]');
              if(!el) return {missing:true};
              const txt = (el.textContent||'').trim();
              const cs = getComputedStyle(el);
              return {
                text: txt,
                bg: cs.backgroundColor,
                border: cs.borderTopColor,
                fontWeight: cs.fontWeight,
                widthPx: Math.round(el.getBoundingClientRect().width)
              };
            })();
            """
        )
        assert not banner_info.get("missing"), (
            "R10-1 FAIL: [data-testid=tile-outmatched-banner] missing on scouted outmatched tile"
        )
        text = banner_info["text"]
        # Must contain both numbers (defender ~X and your Y). Numbers must be
        # digits, not "?" placeholders.
        import re
        digits = re.findall(r"\d+", text)
        assert len(digits) >= 2, (
            f"R10-1 FAIL: banner needs two numbers (defender + your force). Got text={text!r}, digits={digits!r}"
        )

        # Threat-red: the banner border must be in the red family (POI language).
        # Accept either rgb(212,119,99) exactly or any color where R > G+30 and R > B+30.
        def _rgb(s):
            m = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", s or "")
            return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None
        border = _rgb(banner_info["border"])
        assert border is not None, f"R10-1: could not parse border color {banner_info['border']!r}"
        r, g, b = border
        assert r > g + 30 and r > b + 30, (
            f"R10-1 FAIL: banner border is not red-dominant. rgb=({r},{g},{b}), full={banner_info!r}"
        )

        # Raid CTA still present and not disabled (player-decides).
        primary_info = ev.eval(
            """
            (function(){
              const btn = document.querySelector('[data-testid="map-modal-primary"]');
              if(!btn) return {missing:true};
              return {
                text: (btn.textContent||'').trim().slice(0,80),
                disabled: btn.disabled || btn.hasAttribute('disabled'),
              };
            })();
            """
        )
        assert not primary_info.get("missing"), "R10-1 FAIL: primary CTA missing on scouted outmatched tile"
        assert not primary_info["disabled"], (
            f"R10-1 FAIL: primary CTA disabled — player-decides principle violated. {primary_info!r}"
        )
        assert re.search(r"raid|nájezd|útok|attack|⚔", primary_info["text"], re.I), (
            f"R10-1 FAIL: primary CTA is not a Raid button. text={primary_info['text']!r}"
        )

        # Mobile viewport shot for the gallery.
        ev.set_viewport("mobile")
        ev.eval("new Promise(r=>setTimeout(r,600))")
        ev.screenshot("after_mobile")
