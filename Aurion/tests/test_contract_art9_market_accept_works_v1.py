"""CONTRACT art. 9 — the market accept the play client POSTs must trade.

Contract sentence: "TRH: nabídky jdou přijmout a zdroje se reálně vymění."

Playtester CONTRACT AUDIT 2026-07-16 (iteration 2), blocks-loop finding 1:
both market CTAs POSTed /api/game/market/accept_offer which the server
mounts ON GET ONLY (legacy `handle_market_get_api`) — every accept returned
404 not_found, the UI swallowed it, and two accepts produced zero resource
exchange (deltas were pure production). Trading was impossible.

Fix: market.js doMarketAccept posts the session-authed POST route
/api/game/market/accept; the route honors the client's client_request_id
as the replay idempotency key.

This test pins the whole player boundary:
  1. static: the path doMarketAccept posts is NOT the GET-only legacy path;
  2. end-to-end: POSTing exactly that path with the client's body shape
     accepts a real offer and the acceptor's resources actually change.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _client_accept_path() -> str:
    src = (Path("aurion_web") / "js" / "market.js").read_text(encoding="utf-8")
    # NOTE the escaped paren: `doMarketAccept[\s\S]*?` also matched the
    # earlier doMarketAcceptNpc function and captured its quick route,
    # making the first version of this test vacuously green (caught by the
    # red-proof run; named mistake 13).
    m = re.search(
        r"function doMarketAccept\(offerId\)[\s\S]*?apiPostConfirm\(\s*[\"']([^\"']+)[\"']",
        src,
    )
    assert m, "art9 pre: cannot find doMarketAccept's POST path in market.js"
    return m.group(1)


def test_art9_client_accept_path_is_not_the_get_only_legacy_route_v1():
    path = _client_accept_path()
    assert path != "/api/game/market/accept_offer", (
        "CONTRACT art.9 FAIL: doMarketAccept still POSTs "
        "/api/game/market/accept_offer, which is mounted on GET only — "
        "every accept 404s and no trade ever happens (audit iter-2, "
        "finding 1)."
    )


def test_art9_market_accept_exchanges_resources_v1(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    contract = str(Path("game") / "contracts" / "game_contract_v0.json")

    def tick(n: int = 1) -> None:
        for _ in range(int(n)):
            run_tick(str(wd), contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        def start_guest() -> str:
            st, obj, _h = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={"client": "web"})
            assert st == 200 and obj.get("ok") is True, obj
            return str(obj.get("player_id") or "")

        pid_b = start_guest()  # the accepting player (the play client's role)
        tick(2)
        pid_a = "npc_trader"   # offer creator: the NPC trader village that
        #                        ships with init_workdir (v_npc_trader) —
        #                        exactly whose offers the market modal lists.

        # Grant both villages a Marketplace + tradable resources directly in
        # the truth file (the trade gate needs market lvl >= 1; building it
        # for real is not what this test pins).
        vp = wd / "villages.json"
        vdoc = json.loads(vp.read_text(encoding="utf-8"))
        vmap = vdoc["villages"]
        vids = {}
        for pid in (pid_a, pid_b):
            vid = next(k for k, v in sorted(vmap.items())
                       if isinstance(v, dict) and str(v.get("owner_id") or "") == pid)
            vids[pid] = vid
            vmap[vid].setdefault("buildings", {})["market"] = 1
            vmap[vid]["resources"] = {"wood": 500, "clay": 500, "iron": 500, "food": 500}
        vp.write_text(json.dumps(vdoc, ensure_ascii=False, sort_keys=True), encoding="utf-8")

        def resources(pid: str) -> dict:
            vm = json.loads(vp.read_text(encoding="utf-8"))["villages"]
            r = vm[vids[pid]].get("resources") or {}
            return {k: int(r.get(k) or 0) for k in ("wood", "clay", "iron", "food")}

        # The trader creates an offer: give 30 clay, get 50 wood.
        from game.mvp.market import create_offer
        off = create_offer(str(wd), player_id=pid_a,
                           give={"clay": 30}, get={"wood": 50},
                           client_tx_id="t_art9_create")
        assert isinstance(off, dict) and off.get("ok") is True, off
        offer_id = str((off.get("offer") or {}).get("offer_id") or off.get("offer_id") or "")
        assert offer_id, off

        # Player B accepts through EXACTLY the path + body shape the play
        # client sends (apiPost injects player_id + client_request_id).
        before_b = resources(pid_b)
        path = _client_accept_path()
        st, acc, _h = http_json(
            "127.0.0.1", port, "POST", path,
            body={"player_id": pid_b, "offer_id": offer_id,
                  "client_request_id": "ui_t_art9"},
        )
        assert st != 404, (
            f"CONTRACT art.9 FAIL: the client's accept path {path!r} is not "
            f"mounted for POST — the trade dies as 404 not_found and the "
            f"player sees nothing (audit iter-2, finding 1)."
        )
        assert st == 200 and isinstance(acc, dict) and acc.get("ok") is True, (
            f"CONTRACT art.9 FAIL: accept returned ({st}, {acc!r})."
        )

        after_b = resources(pid_b)
        assert after_b["wood"] == before_b["wood"] - 50, (before_b, after_b)
        assert after_b["clay"] == before_b["clay"] + 30, (before_b, after_b)

        # Replaying the same client_request_id must not double-trade.
        st2, acc2, _h = http_json(
            "127.0.0.1", port, "POST", path,
            body={"player_id": pid_b, "offer_id": offer_id,
                  "client_request_id": "ui_t_art9"},
        )
        assert st2 == 200, (st2, acc2)
        assert resources(pid_b) == after_b, "replayed accept traded twice"
