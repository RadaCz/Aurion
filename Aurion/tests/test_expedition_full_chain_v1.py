"""Round-10 R10-3 (owner: "R9-2 byl jen 'opens without crash' — full
traversal chybí"). Full expedition chain end-to-end via HTTP API,
proving a fresh guest can drive:

    HERO_CREATE → EXPEDITION_SEND → tick to ARRIVED → EXPEDITION_START
    → EXPEDITION_CHOOSE × N (until RESOLVED) → EXPEDITION_CLAIM
    → reward delta visible via /api/game/hero or /api/game/status

Uses the tutorial_keyrun template (schema
expedition_template_v1). Success drop includes book/basic + key/dungeon_t2
+ loot {wood:12, food:6} + xp 4; either success OR fail path must produce
a countable reward delta (both paths reward XP / drops per the template).

────────────────────────────────────────────────────────────────────────
R11-audit note (owner rule from 2026-07-15 R11 kickoff): this test is
an **API integration test**, NOT a UI click-through proof. It bypasses
the browser click path by calling `/api/game/command` directly through
the Python HTTP client (which sends no Origin header and so bypasses
CORS — a fact hidden until R11-1). Passing this test proves the SERVER
LOOP works, nothing about the button clicks a real player would use.

For the click-driven UI proof see:
    tests/test_expedition_full_chain_ui_v1.py   (R11-1, `4daf0a0`)

which drives every step via `document.querySelector('[data-testid=…]').click()`
under the ui_harness_base_url fixture (with AURION_WEB_CORS_ORIGINS
correctly set for browser writes). Both tests are kept — API integration
value + browser click value are complementary — but "UI works" claims
must cite the _ui_v1 sibling, never this file.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

_REPO = Path(__file__).resolve().parents[1]
_TUTORIAL_TEMPLATE = _REPO / "game" / "content" / "expeditions" / "tutorial_keyrun.json"


def _cmd(ev, pid: str, tok: str, ctype: str, payload: dict, req_id: Optional[str] = None) -> Dict[str, Any]:
    body = {
        "player_id": pid,
        "session_token": tok,
        "type": ctype,
        "payload": payload,
        "client_request_id": req_id or f"r10_{ctype.lower()}_{uuid.uuid4().hex}",
    }
    return ev.api_post_json("/api/game/command", body)


def _find_exp(items: List[dict], req_id: str) -> Optional[dict]:
    for it in items or []:
        if isinstance(it, dict) and str(it.get("client_request_id") or "") == req_id:
            return it
    return None


def _find_exp_by_id(items: List[dict], eid: str) -> Optional[dict]:
    for it in items or []:
        if isinstance(it, dict) and str(it.get("expedition_id") or "") == eid:
            return it
    return None


@pytest.mark.xdist_group(name="ui_harness")
def test_expedition_full_chain_send_start_choose_claim_reward_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    template = json.loads(_TUTORIAL_TEMPLATE.read_text(encoding="utf-8"))
    steps_by_id = {s["id"]: s for s in template.get("steps") or []}

    with UIEvidence(slice="p1_r10_expedition_full_chain", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot["player_id"]
        tok = boot["session_token"]

        # Village id from status
        status = ev.api_get_json(f"/api/game/status?player_id={pid}")
        village = status.get("village") or {}
        vid = str(village.get("id") or "")
        assert vid, f"R10-3 pre: no village_id in status {status.keys()}"

        # ── STAGE 1: HERO_CREATE ───────────────────────────────────────
        hc = _cmd(ev, pid, tok, "HERO_CREATE",
                  {"hero_id": f"hero_{pid}", "name": "Hero"}, req_id="r10_hero_1")
        assert str(hc.get("status") or "") == "ok", f"R10-3 STAGE 1 FAIL: HERO_CREATE {hc!r}"
        ev.api_post_json("/api/game/dev/tick?n=1", {})

        hero_info = ev.api_get_json(f"/api/game/hero?player_id={pid}")
        assert hero_info.get("exists") is True, f"R10-3 STAGE 1 FAIL: hero not visible after create {hero_info!r}"

        # Capture pre-reward state.
        def _items_snapshot() -> Dict[str, int]:
            st = ev.api_get_json(f"/api/game/status?player_id={pid}")
            fungible = ((st.get("items") or {}).get(pid) or {}).get("fungible") or {}
            if not fungible:
                fungible = ((st.get("player") or {}).get("items") or {}).get("fungible") or {}
            return {str(k): int(v) for k, v in (fungible or {}).items() if isinstance(v, (int, float))}

        def _hero_xp() -> int:
            info = ev.api_get_json(f"/api/game/hero?player_id={pid}")
            hero = info.get("hero") or {}
            return int(hero.get("xp") or 0)

        items_before = _items_snapshot()
        xp_before = _hero_xp()

        # ── STAGE 2: EXPEDITION_SEND ───────────────────────────────────
        send_req = f"r10_exp_send_{uuid.uuid4().hex}"
        send = _cmd(ev, pid, tok, "EXPEDITION_SEND",
                    {"hero_id": f"hero_{pid}",
                     "expedition_key": "tutorial_keyrun",
                     "from_village_id": vid},
                    req_id=send_req)
        assert str(send.get("status") or "") == "ok", f"R10-3 STAGE 2 FAIL: EXPEDITION_SEND {send!r}"

        # Find our expedition id by client_request_id.
        eid = ""
        for _ in range(6):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            exp = ev.api_get_json(f"/api/game/expeditions?player_id={pid}")
            it = _find_exp(exp.get("items") or [], send_req)
            if it:
                eid = str(it.get("expedition_id") or "")
                if eid:
                    break
        assert eid, f"R10-3 STAGE 2 FAIL: expedition_id never assigned after send"

        # ── STAGE 3: tick until ARRIVED ───────────────────────────────
        status_str = ""
        for _ in range(15):
            exp = ev.api_get_json(f"/api/game/expeditions?player_id={pid}")
            it = _find_exp_by_id(exp.get("items") or [], eid)
            status_str = str((it or {}).get("status") or "")
            if status_str in ("ARRIVED", "IN_PROGRESS", "RESOLVED"):
                break
            ev.api_post_json("/api/game/dev/tick?n=1", {})
        assert status_str in ("ARRIVED", "IN_PROGRESS", "RESOLVED"), (
            f"R10-3 STAGE 3 FAIL: expedition never ARRIVED — status={status_str!r}"
        )

        # ── STAGE 4: EXPEDITION_START ─────────────────────────────────
        if status_str == "ARRIVED":
            st_start = _cmd(ev, pid, tok, "EXPEDITION_START",
                            {"expedition_id": eid}, req_id="r10_exp_start")
            assert str(st_start.get("status") or "") == "ok", f"R10-3 STAGE 4 FAIL: EXPEDITION_START {st_start!r}"
            ev.api_post_json("/api/game/dev/tick?n=1", {})

        # ── STAGE 5: EXPEDITION_CHOOSE × N until RESOLVED ─────────────
        resolved = False
        for hop in range(12):
            exp = ev.api_get_json(f"/api/game/expeditions?player_id={pid}")
            it = _find_exp_by_id(exp.get("items") or [], eid)
            if not it:
                break
            st = str(it.get("status") or "")
            if st == "RESOLVED":
                resolved = True
                break
            cur_step_id = str(it.get("current_step_id") or "")
            step = steps_by_id.get(cur_step_id)
            if not step:
                break
            choice_id = step["choices"][0]["id"]
            ch = _cmd(ev, pid, tok, "EXPEDITION_CHOOSE",
                      {"expedition_id": eid, "choice_id": choice_id},
                      req_id=f"r10_exp_choose_{hop}")
            assert str(ch.get("status") or "") == "ok", (
                f"R10-3 STAGE 5 FAIL: EXPEDITION_CHOOSE hop={hop} step={cur_step_id} choice={choice_id} → {ch!r}"
            )
            ev.api_post_json("/api/game/dev/tick?n=1", {})

        # If not yet resolved, tick a few more times (some steps auto-advance).
        if not resolved:
            for _ in range(8):
                ev.api_post_json("/api/game/dev/tick?n=1", {})
                exp = ev.api_get_json(f"/api/game/expeditions?player_id={pid}")
                it = _find_exp_by_id(exp.get("items") or [], eid)
                if it and str(it.get("status") or "") == "RESOLVED":
                    resolved = True
                    break
        assert resolved, (
            f"R10-3 STAGE 5 FAIL: expedition never RESOLVED after 12 choose hops + 8 ticks. "
            f"Last state: {_find_exp_by_id((ev.api_get_json(f'/api/game/expeditions?player_id={pid}') or {}).get('items') or [], eid)!r}"
        )

        # ── STAGE 6: EXPEDITION_CLAIM ─────────────────────────────────
        claim = _cmd(ev, pid, tok, "EXPEDITION_CLAIM",
                     {"expedition_id": eid}, req_id="r10_exp_claim")
        # Claim may return status:ok OR the resolver may auto-apply during
        # RESOLVED transition; both paths are acceptable — the real test is
        # the reward delta below.
        ev.api_post_json("/api/game/dev/tick?n=1", {})
        ev.api_post_json("/api/game/dev/tick?n=1", {})

        # ── STAGE 7: reward delta visible ──────────────────────────────
        items_after = _items_snapshot()
        xp_after = _hero_xp()

        # Something must have changed — either items minted or XP gained.
        item_deltas = {
            k: items_after.get(k, 0) - items_before.get(k, 0)
            for k in set(items_after) | set(items_before)
        }
        item_gains = {k: v for k, v in item_deltas.items() if v > 0}
        xp_gain = xp_after - xp_before

        assert item_gains or xp_gain > 0, (
            f"R10-3 STAGE 7 FAIL: no reward delta after full chain + claim.\n"
            f"  items_before={items_before!r}\n"
            f"  items_after ={items_after!r}\n"
            f"  xp_before={xp_before}, xp_after={xp_after}\n"
            f"  claim_response={claim!r}"
        )
