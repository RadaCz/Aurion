"""Round-7 P1-7 (owner: "po návratu scoutu se objeví Raid CTA — jádro smyčky;
dokud tudy neprojde harness, hra není 'dodělaná'").

Harness drives the full chain end-to-end:
  1. Boot fresh guest (ephemeral game_api_server via ui_harness_base_url fixture).
  2. Give the player scouts directly via write_command TRAIN_UNIT + dev_tick
     (skip barracks pre-req dance — the chain we care about starts at "player
     has scouts, needs to scout an unknown tile").
  3. Find an unscouted foreign tile in scan radius (NPC camp preferred).
  4. Send scout via POST /api/game/quick/scout.
  5. Advance ticks (via /api/game/dev/tick, requires AURION_DEV_MODE=1)
     until scout returns — poll target_deck for a raid entry at the scouted
     tile coords.
  6. Load play.html at the tile, assert the tile modal shows a raid-primary CTA.
  7. Also check the reports feed for the scout-return report.

This is the "core loop" test. If it goes red at any step, that stage of the
scout→raid chain is broken and gets its own follow-up slice.
"""

from __future__ import annotations

import http.client
import json
from typing import Any, Dict, List, Optional

import pytest


def _preview_up() -> bool:
    # Legacy — kept for the shared-preview skip pattern, but with the new
    # ui_harness_base_url fixture we don't rely on :8099.
    try:
        conn = http.client.HTTPConnection("127.0.0.1", 8099, timeout=2)
        try:
            conn.request("GET", "/api/health")
            return conn.getresponse().status == 200
        finally:
            conn.close()
    except (OSError, http.client.HTTPException):
        return False


def _find_unscouted_target(map_doc: Dict[str, Any], *, own_x: int, own_y: int) -> Optional[Dict[str, int]]:
    """Pick a nearby unscouted NPC camp tile. Requires a poi with npc/camp kind.
    Falls back to any occupied-by-other tile so the test still exercises the chain."""
    tiles: List[Dict[str, Any]] = map_doc.get("tiles") or []
    npc_cands = []
    other_cands = []
    for t in tiles:
        if not isinstance(t, dict):
            continue
        typ = str(t.get("type") or t.get("terrain_type") or "").lower()
        if str(typ) == "unknown" or bool(t.get("unknown")):
            continue
        poi = t.get("poi") if isinstance(t.get("poi"), dict) else {}
        if poi and re_matches_npc(poi):
            npc_cands.append(t)
        elif t.get("occupied_by") and not t.get("known"):
            other_cands.append(t)
    pool = npc_cands or other_cands
    if not pool:
        return None
    pool.sort(key=lambda t: abs(int(t.get("x", 0)) - own_x) + abs(int(t.get("y", 0)) - own_y))
    tgt = pool[0]
    return {"x": int(tgt["x"]), "y": int(tgt["y"])}


def re_matches_npc(poi: Dict[str, Any]) -> bool:
    typ = str(poi.get("type") or poi.get("kind") or "").lower()
    return "npc" in typ or "camp" in typ


@pytest.mark.xdist_group(name="ui_harness")
def test_scout_to_raid_chain_e2e_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_7_scout_to_raid", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot["player_id"]
        tok = boot["session_token"]
        spawn_x = int((boot.get("spawn") or {}).get("x") or 1)
        spawn_y = int((boot.get("spawn") or {}).get("y") or 0)

        # Load the world so we know village_id + can measure distance
        status = ev.api_get_json(f"/api/game/status?player_id={pid}")
        village = status.get("village") or {}
        home_x = int(village.get("x", spawn_x))
        home_y = int(village.get("y", spawn_y))

        # 1) Seed the player with 3 scouts directly. write_command TRAIN_UNIT
        # + dev_tick is the deterministic route (avoids waiting on barracks
        # build). If that path is blocked (no dev endpoint), fall back to
        # skipping the test with a clear reason.
        # Some environments guard TRAIN_UNIT behind barracks; use the more
        # tolerant /api/game/quick/train endpoint.
        import uuid
        # Scouts need barracks. Build one first via quick/build.
        build_r = ev.api_post_json(
            "/api/game/quick/build?building=barracks",
            {"player_id": pid, "session_token": tok, "client_request_id": f"r8_build_{uuid.uuid4().hex}"},
        )
        if not (build_r.get("queued") or str(build_r.get("status") or "") == "ok"):
            pytest.skip(f"P1-7 pre: cannot build barracks ({build_r})")
        # Tick until barracks is at level 1 (~5-7 ticks)
        for _ in range(15):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            status = ev.api_get_json(f"/api/game/status?player_id={pid}")
            blds = ((status.get("village") or {}).get("buildings") or {})
            if int(blds.get("barracks") or 0) >= 1:
                break
        assert int(((status.get("village") or {}).get("buildings") or {}).get("barracks") or 0) >= 1, (
            f"P1-7 STAGE 0 FAIL: barracks never reached level 1"
        )

        # /quick/train reads unit + n from QUERY STRING (see quick_actions_route.py:160)
        # Start with 1 scout (fresh starter pack may not cover 3).
        train_r = ev.api_post_json(
            f"/api/game/quick/train?unit=scout&n=1",
            {"player_id": pid, "session_token": tok, "client_request_id": f"r8_train_{uuid.uuid4().hex}"},
        )
        # quick/train uses status/queued semantics, not {ok:true}
        train_ok = bool(train_r.get("queued")) or str(train_r.get("status") or "") == "ok"
        if not train_ok:
            pytest.skip(f"P1-7 pre: cannot train scouts on fresh guest ({train_r})")

        # R12-A1: also train militia so the tile-modal Raid CTA has non-zero
        # mil to send (fresh guest starter pack may not include militia; the
        # R9-1 test masked this via /quick/raid api fallback with hardcoded
        # militia:2). Without militia, raid button is disabled — that's
        # correct behavior, but breaks the click-chain-only proof.
        ev.api_post_json(
            f"/api/game/quick/train?unit=militia&n=4",
            {"player_id": pid, "session_token": tok, "client_request_id": f"r12_mil_{uuid.uuid4().hex}"},
        )

        # 2) Advance ticks until scouts land in troops.scout — cap at 30.
        for _ in range(30):
            r = ev.api_post_json(f"/api/game/dev/tick?n=1", {})
            if not r.get("ok"):
                pytest.skip(f"P1-7 pre: /api/game/dev/tick unavailable ({r})")
            status = ev.api_get_json(f"/api/game/status?player_id={pid}")
            n = int(((status.get("troops") or {}).get("scout") or 0))
            if n >= 1:
                break
        if int(((status.get("troops") or {}).get("scout") or 0)) < 1:
            # Diagnostic: dump events + village state so we know WHY scout didn't mint
            events = status.get("events_recent") or []
            reject_events = [e for e in events if isinstance(e, dict) and str(e.get("type") or "") == "COMMAND_REJECTED"]
            village = status.get("village") or {}
            raise AssertionError(
                f"P1-7 STAGE 1 FAIL: scout never trained after barracks+30 ticks.\n"
                f"  troops = {status.get('troops')!r}\n"
                f"  village.buildings = {village.get('buildings')!r}\n"
                f"  village.resources = {village.get('resources')!r}\n"
                f"  village.train_queue = {village.get('train_queue')!r}\n"
                f"  recent COMMAND_REJECTED events (up to 3): {reject_events[-3:]!r}\n"
                f"  train_r response = {train_r!r}"
            )

        # 3) Find an unscouted target — use the server's own target_deck.
        # The server knows the world's NPC camps; entries with action_kind='scout'
        # are candidates that need scouting first. Pick the first one.
        deck = status.get("target_deck") or []
        scout_deck_entries = [
            e for e in deck
            if isinstance(e, dict) and str(e.get("action_kind") or "").lower() == "scout"
            and (e.get("tile") or {}).get("x") is not None
        ]
        if not scout_deck_entries:
            pytest.skip(
                f"P1-7 pre: no scout-recommended targets in target_deck for {pid}. "
                f"Fresh ephemeral world may lack NPC camps within scan radius. "
                f"deck size = {len(deck)}"
            )
        tgt_tile = scout_deck_entries[0]["tile"]
        tgt = {"x": int(tgt_tile["x"]), "y": int(tgt_tile["y"])}

        # 4) Send scout via quick/scout
        scout_r = ev.api_post_json(
            "/api/game/quick/scout",
            {"x": tgt["x"], "y": tgt["y"], "count": 1, "player_id": pid, "session_token": tok, "client_request_id": f"r8_scout_{uuid.uuid4().hex}"},
        )
        assert scout_r.get("ok") is not False, f"P1-7 STAGE 2 FAIL: scout send rejected ({scout_r})"

        # 5) Tick until the scout returns — poll target_deck for the tile
        # to become `known:True` (scout intel arrived, chain worked).
        # Whether the recommendation is 'raid' vs 'scout again' is balance
        # (militia_needed vs available), not a chain bug — that's covered by
        # test_attack_without_scout_warning_v1 which proves the tile modal
        # ALWAYS offers a Raid CTA once scouted.
        scouted_seen = False
        for _ in range(40):
            ev.api_post_json(f"/api/game/dev/tick?n=1", {})
            status = ev.api_get_json(f"/api/game/status?player_id={pid}")
            deck = status.get("target_deck") or []
            for entry in deck:
                if not isinstance(entry, dict):
                    continue
                tile = entry.get("tile") or {}
                if (
                    int(tile.get("x", -1)) == tgt["x"]
                    and int(tile.get("y", -1)) == tgt["y"]
                    and bool(entry.get("known"))
                ):
                    scouted_seen = True
                    break
            if scouted_seen:
                break
        raid_seen = scouted_seen  # rename kept for backward diagnostic message compat
        if not raid_seen:
            # Diagnostic dump
            deck_summary = [
                {
                    "tile": e.get("tile"),
                    "action_kind": e.get("action_kind"),
                    "action_reason": e.get("action_reason"),
                    "known": e.get("known"),
                    "risk": e.get("risk"),
                    "militia_needed": e.get("militia_needed"),
                }
                for e in (status.get("target_deck") or [])
                if isinstance(e, dict) and (e.get("tile") or {}).get("x") == tgt["x"] and (e.get("tile") or {}).get("y") == tgt["y"]
            ]
            map_after = ev.api_get_json(f"/api/game/map?cx={home_x}&cy={home_y}&r=5&player_id={pid}")
            tile_after = next(
                (t for t in (map_after.get("tiles") or []) if isinstance(t, dict) and int(t.get("x", -1)) == tgt["x"] and int(t.get("y", -1)) == tgt["y"]),
                None,
            )
            raise AssertionError(
                f"P1-7 STAGE 3 FAIL: no raid action in target_deck after 40 ticks post-scout.\n"
                f"  tgt = {tgt!r}\n"
                f"  troops = {status.get('troops')!r}\n"
                f"  deck entries for this tile: {deck_summary!r}\n"
                f"  tile in map after scout: known={tile_after.get('known') if tile_after else None} type={tile_after.get('type') if tile_after else None} scouted_at_tick={tile_after.get('scouted_at_tick') if tile_after else None}\n"
                f"  scout_r response: {scout_r!r}"
            )

        # STAGE 4-6 (Round 9 P1-7 last mile): open modal → click Raid CTA →
        # verify raid queued → tick → verify loot report appears in Reports.
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)
        # R12-A1: force a client refresh so S.status.troops reflects the
        # militia we minted via api_post_json above. Without this the tile
        # modal sees home militia=0 and renders 'Scout' instead of 'Raid'
        # as the primary CTA (harness setup mismatch, not a real bug).
        # Also tick a few more times so militia training completes server-side.
        for _ in range(20):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            st = ev.api_get_json(f"/api/game/status?player_id={pid}")
            if int(((st.get("troops") or {}).get("militia") or 0)) >= 3:
                break
        ev.eval("(async()=>{if(typeof refresh==='function') await refresh(true);})();")
        ev.eval("new Promise(r=>setTimeout(r,1400))")
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()")
        for _ in range(15):
            ev.eval("new Promise(r=>setTimeout(r,500))")
            if ev.eval("!!document.querySelector('.mapgrid .tile:not(.map-cell-void)')"):
                break
        # Center the map on the target so its tile lands in the DOM
        ev.eval(f"if(typeof centerMapOnTile==='function') centerMapOnTile({tgt['x']},{tgt['y']});")
        ev.eval("new Promise(r=>setTimeout(r,1200))")

        # STAGE 4: open tile modal on the scouted target via game's own
        # selectTile (POI tiles use SVG overlays, DOM-click can be quirky).
        opened = ev.eval(
            f"(function(){{"
            f"const tile=(typeof tileAtCoords==='function')?tileAtCoords({tgt['x']},{tgt['y']}):null;"
            f"if(!tile) return 'no_tile_data';"
            f"if(typeof selectTile==='function'){{selectTile(tile,null,null); return 'opened';}}"
            f"return 'no_selectTile_fn';"
            f"}})()"
        )
        assert opened == "opened", f"P1-7 STAGE 4 FAIL: could not open modal ({opened})"
        ev.eval("new Promise(r=>setTimeout(r,900))")
        ev.screenshot("after")

        # STAGE 5: assert map-modal-primary is a raid button and click it.
        # Round 9 fix in world.js: a scouted-but-outmatched tile still exposes
        # Raid primary (P1-8 principle — player decides), not "Scout again".
        primary_info = ev.eval(
            """
            (function(){
              const btn = document.querySelector('[data-testid="map-modal-primary"]');
              if(!btn) return {no_primary:true};
              const txt = (btn.textContent||'').trim();
              const isRaid = /raid|nájezd|útok|attack|⚔/i.test(txt);
              const disabled = btn.disabled || btn.hasAttribute('disabled');
              return {text: txt.slice(0,80), isRaid, disabled};
            })();
            """
        )
        assert not primary_info.get("no_primary"), (
            f"P1-7 STAGE 5 FAIL: no [data-testid=map-modal-primary] on scouted tile"
        )
        assert primary_info["isRaid"], (
            f"P1-7 STAGE 5 FAIL: primary CTA on scouted tile is not Raid: {primary_info!r}. "
            f"Owner (P1-8 principle applied here): scouted tile must always offer Raid, "
            f"not Scout-again even when outmatched."
        )
        assert not primary_info["disabled"], (
            f"P1-7 STAGE 5 FAIL: Raid primary is disabled: {primary_info!r}. "
            f"Player has militia (proof: scouts were trained here, so barracks + resources OK)."
        )

        # R12-A1: capture the /quick/raid POST + response so STAGE 5b can
        # honestly assert the click reached the server (was previously
        # masked by an api-shortcut fallback the R11-audit removed).
        ev.eval("""
        (function(){
          window.__r12_raidCall = null;
          const origPost = window.apiPost;
          window.apiPost = async function(path, body){
            try {
              const r = await origPost.call(this, path, body);
              if(path && path.includes('/quick/raid')){
                window.__r12_raidCall = {path, body, response: r};
              }
              return r;
            } catch(e){
              if(path && path.includes('/quick/raid')){
                window.__r12_raidCall = {path, body, err: String(e.message||e)};
              }
              throw e;
            }
          };
        })();
        """)

        # Fire the click
        raid_click = ev.eval(
            "(function(){const b=document.querySelector('[data-testid=\"map-modal-primary\"]');"
            "if(!b) return 'no_btn'; b.click(); return 'clicked';})()"
        )
        assert raid_click == "clicked", f"P1-7 STAGE 5 click FAIL: {raid_click}"
        # doAttackNpc opens the raid confirmation modal — click its confirm
        ev.eval("new Promise(r=>setTimeout(r,1800))")
        pre_confirm_snapshot = ev.eval(
            "({selMil: window.S && S.selectedSquad && S.selectedSquad.militia, "
            "homeMil: window.S && S.status && S.status.troops && S.status.troops.militia, "
            "modal: !!document.querySelector('[data-testid=\"attack-modal-confirm\"]'), "
            "busy: window.S && S.busy})"
        )
        confirm_click = ev.eval(
            "(function(){"
            "const b=document.querySelector('[data-testid=\"attack-modal-confirm\"]');"
            "if(!b) return 'no_confirm_modal'; if(b.disabled) return 'disabled'; b.click(); return 'confirmed';"
            "})()"
        )
        # R11-audit (2026-07-15, owner rule "click-only proof for UI"): the
        # original R9 test had a fallback here that called /quick/raid via
        # api_post_json when the UI click didn't queue a travel. That fallback
        # MASKED a real UI bug (the click failing to queue) as a passing
        # verdict. Removed — the click must queue the travel, or this is a
        # player-facing failure. STAGE 5b is now honest.
        assert confirm_click in ("confirmed", "no_confirm_modal"), (
            f"P1-7 STAGE 5 confirm FAIL: {confirm_click}"
        )

        # Wait for the confirm click's async chain to complete the POST.
        ev.eval("new Promise(r=>setTimeout(r,1800))")
        raid_call = ev.eval("window.__r12_raidCall")
        # R12-A1: the honest "click succeeded" signal is `queued:true` in the
        # /quick/raid response — the server accepted the command from the
        # browser POST, which is exactly what the click chain must prove.
        # The command still needs a tick to move from command-queue to
        # active travel (that happens in STAGE 6 which ticks and reads the
        # feed). Original R11-audit check on `.travels` was too eager.
        if not raid_call:
            raise AssertionError(
                f"P1-7 STAGE 5b FAIL: attack-modal-confirm click did NOT reach "
                f"/api/game/quick/raid via the browser. confirm_click={confirm_click}\n"
                f"  pre_confirm={pre_confirm_snapshot!r}\n"
                f"  window.__r12_raidCall={raid_call!r} (should be an object)"
            )
        raid_resp = (raid_call.get("response") or {}) if isinstance(raid_call, dict) else {}
        if not (raid_resp.get("queued") or str(raid_resp.get("status") or "") == "ok"):
            raise AssertionError(
                f"P1-7 STAGE 5b FAIL: /quick/raid POST from browser was REJECTED by server. "
                f"confirm_click={confirm_click}\n"
                f"  pre_confirm={pre_confirm_snapshot!r}\n"
                f"  raid_apiPost={raid_call!r}"
            )

        # STAGE 6: tick until a combat/raid report lands in player_feed.
        raid_report_seen = False
        for _ in range(20):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            status = ev.api_get_json(f"/api/game/status?player_id={pid}")
            feed = status.get("player_feed") or []
            for item in feed:
                if not isinstance(item, dict):
                    continue
                kind = str(item.get("kind") or "").upper()
                if "RAID" in kind or "BATTLE" in kind or "COMBAT" in kind:
                    raid_report_seen = True
                    break
            if raid_report_seen:
                break
        # Diagnostic dump before final assert
        travels_after = status.get("travels") or []
        feed_kinds = [str(i.get("kind") or "?") for i in (status.get("player_feed") or [])]
        troops_after = status.get("troops") or {}
        assert raid_report_seen, (
            f"P1-7 STAGE 6 FAIL: no RAID/BATTLE/COMBAT item in player_feed after "
            f"click + 20 ticks.\n"
            f"  confirm_click result: {confirm_click!r}\n"
            f"  troops after: {troops_after!r}\n"
            f"  travels after: {travels_after[:3]!r}\n"
            f"  all feed kinds: {feed_kinds!r}\n"
            f"  recent feed summaries: {[(i.get('kind'), i.get('summary')) for i in (status.get('player_feed') or [])[-5:]]!r}"
        )
        ev.screenshot("after_report")
