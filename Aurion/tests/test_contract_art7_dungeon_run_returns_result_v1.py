"""CONTRACT art. 7 — a dungeon run must RETURN something to the player.

Contract sentence: "DUNGEON: klíč → výprava do kobky → gear drop → nasadit →
viditelně silnější v boji. Po vítězství jasný další cíl."
Universal standard 3: "Každé selhání řekne PROČ a CO DÁL. Tichý fail neexistuje."

Playtester CONTRACT AUDIT 2026-07-16, finding 2: "Enter dungeon" consumed the
key AND ~9 militia, then NOTHING — no DUNGEON_RESULT in feed, Reports dungeon
filter empty, no gear, no returning march, after 60+ ticks.

Why this shipped green: the existing `test_dungeon_raid_produces_report` has
CONDITIONAL assertions (`if reports_dir.exists(): if report_files:`) — when no
report is written the test still passes. This test replaces that hole with
hard assertions over the SAME HTTP surface the UI reads:

  POST /api/game/command DUNGEON_RAID (exact UI payload shape from combat.js
  executeDungeonRaidWithTactic) → tick → HARD assert:
    * either the command is REJECTED with a reason (and then troops+keys are
      UNTOUCHED — a rejected raid must never burn anything), or
    * it is APPLIED and then: a kind="dungeon" report is listed by
      /api/game/reports/recent AND a DUNGEON_RESULT item is in
      status.player_feed. Troop losses may be zero or more, but the outcome
      must be VISIBLE.

Either way, "resources consumed + nothing visible" is asserted impossible.
"""

from __future__ import annotations

import uuid

import pytest


def _post(client, path, body):
    return client.post_json(path, body)


@pytest.mark.xdist_group(name="heavy_io")
def test_contract_art7_dungeon_raid_visible_outcome_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_art7_dungeon_outcome", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]

        # Train militia and tick until we have a squad.
        ev.api_post_json(
            f"/api/game/quick/train?unit=militia&n=8",
            {"player_id": pid, "session_token": tok,
             "client_request_id": f"art7_train_{uuid.uuid4().hex}"},
        )
        mil = 0
        for _ in range(40):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            st = ev.api_get_json(f"/api/game/status?player_id={pid}")
            mil = int((st.get("troops") or {}).get("militia") or 0)
            if mil >= 5:
                break
        assert mil >= 1, f"art7 pre: could not train militia (have {mil})"

        # Find a tier-1 dungeon POI (no key gate) near home via the map API.
        st = ev.api_get_json(f"/api/game/status?player_id={pid}")
        v = st.get("village") or {}
        hx, hy = int(v.get("x") or 0), int(v.get("y") or 0)
        dungeon = None
        for r in (6, 10, 14):
            m = ev.api_get_json(f"/api/game/map?cx={hx}&cy={hy}&r={r}&player_id={pid}")
            for tile in (m.get("tiles") or []):
                poi = tile.get("poi") or {}
                if str(poi.get("type") or "").lower() == "dungeon" and int(poi.get("tier") or 1) == 1:
                    dungeon = (int(tile["x"]), int(tile["y"]))
                    break
            if dungeon:
                break
        if not dungeon:
            pytest.skip("art7 pre: no tier-1 dungeon POI within r=14 of home")
        dx, dy = dungeon

        # Snapshot pre-raid state.
        st0 = ev.api_get_json(f"/api/game/status?player_id={pid}")
        mil0 = int((st0.get("troops") or {}).get("militia") or 0)
        keys0 = int(st0.get("dungeon_keys") or 0)

        # EXACT UI payload shape (combat.js executeDungeonRaidWithTactic).
        r = ev.api_post_json(
            "/api/game/command",
            {"type": "DUNGEON_RAID",
             "player_id": pid, "session_token": tok,
             "client_request_id": f"art7_raid_{uuid.uuid4().hex}",
             "payload": {"x": dx, "y": dy,
                          "troops": {"militia": min(mil0, 8)},
                          "choice": "hold",
                          "tactic": "AGGRESSIVE_PUSH"}},
        )

        # Let the queued command resolve.
        for _ in range(3):
            ev.api_post_json("/api/game/dev/tick?n=1", {})

        st1 = ev.api_get_json(f"/api/game/status?player_id={pid}")
        mil1 = int((st1.get("troops") or {}).get("militia") or 0)
        keys1 = int(st1.get("dungeon_keys") or 0)
        consumed_something = (mil1 < mil0) or (keys1 < keys0)

        feed = st1.get("player_feed") or []
        dungeon_feed = [it for it in feed if isinstance(it, dict)
                        and str(it.get("kind") or "") == "DUNGEON_RESULT"]
        rejected_feed = [it for it in feed if isinstance(it, dict)
                         and "reject" in str(it.get("kind") or "").lower()]

        rep = ev.api_get_json(f"/api/game/reports/recent?limit=20&player_id={pid}")
        rep_items = rep.get("items") or rep.get("reports") or []
        dungeon_reports = [x for x in rep_items if isinstance(x, dict)
                           and str(x.get("kind") or "").lower() == "dungeon"]

        visible_outcome = bool(dungeon_feed) and bool(dungeon_reports)

        if consumed_something:
            # Troops/keys were spent → the outcome MUST be visible to the player.
            assert visible_outcome, (
                f"CONTRACT art.7 FAIL (silent sink): raid consumed resources "
                f"(militia {mil0}->{mil1}, keys {keys0}->{keys1}) but produced no "
                f"visible outcome. DUNGEON_RESULT in feed: {len(dungeon_feed)}, "
                f"dungeon reports listed: {len(dungeon_reports)}. "
                f"command_response={r!r}"
            )
        else:
            # Nothing consumed → the command must have been visibly rejected
            # (HTTP response carries a reason, or a rejection lands in feed) —
            # silent no-op is also a violation.
            resp_has_reason = isinstance(r, dict) and bool(
                r.get("error") or r.get("reason")
                or (isinstance(r.get("result"), dict)
                    and (r["result"].get("error") or r["result"].get("reason")))
            )
            assert visible_outcome or resp_has_reason or rejected_feed, (
                f"CONTRACT art.7 FAIL (silent no-op): raid consumed nothing and "
                f"surfaced nothing. command_response={r!r}, feed_kinds="
                f"{[str(i.get('kind')) for i in feed[:10] if isinstance(i, dict)]}"
            )
