"""CONTRACT art. 1 — the chosen commander name must survive entry.

Contract sentence: "VSTUP (do 60 s): jméno + frakce → vlastní vesnice. Žádný
anonymní guest dump." Universal standard 4: "Nic nelže."

Playtester CONTRACT AUDIT 2026-07-16 (art. 1 D): the name+faction flow
completes and the village founds — but the UI then shows "Velitel" (the
anonymous fallback) + the raw guest id instead of the chosen name.

Root cause chain:
  * entry_flow passes desired_name → startFreshSession → POST
    /api/game/beta/start body.desired_name. The server DOES persist it
    (REGISTER nickname = desired) — but the beta/start RESPONSE carried no
    display name, and the client's S.sess stored only
    {player_id, session_token, village_id, x, y}. The #meV pill reads
    S.sess.display_name → always empty → anonymous fallback.

This test pins the contract end-to-end at the HTTP layer:
  * beta/start with desired_name returns display_name == the chosen name;
  * the persisted player record (via /api/game/me) carries the nickname.
And at the UI layer: after startFreshSession({desired_name}), the #meV
pill shows the chosen name, not the anonymous fallback.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="heavy_io")
def test_art1_beta_start_returns_and_persists_display_name_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_art1_name_http", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json(
            "/api/game/beta/start",
            {"desired_name": "Radek Zkouska", "faction_id": "ferrogoth"},
        )
        assert boot.get("player_id"), "art1 pre: beta/start failed"
        assert str(boot.get("display_name") or "") == "Radek Zkouska", (
            f"CONTRACT art.1 FAIL: beta/start response has no display_name for "
            f"the chosen commander name (got {boot.get('display_name')!r}) — "
            f"the client cannot show the name it just sent."
        )
        # Persistence proof: the REGISTER command stored the nickname in
        # players.json (server truth). /api/game/me exposes only session
        # meta, so read the truth file the ephemeral server writes.
        import json as _json
        from pathlib import Path as _P
        workdir = str(boot.get("workdir") or "")
        if not workdir:
            me = ev.api_get_json(f"/api/game/me?player_id={boot['player_id']}")
            workdir = str(me.get("workdir") or "")
        assert workdir, "art1 pre: no workdir exposed to verify persistence"
        pdoc = _json.loads((_P(workdir) / "players.json").read_text(encoding="utf-8"))
        prec = (pdoc.get("players") or {}).get(boot["player_id"]) or {}
        assert "Radek" in str(prec.get("nickname") or ""), (
            f"CONTRACT art.1 FAIL: players.json does not carry the chosen "
            f"name (record={ {k: prec.get(k) for k in list(prec)[:8]} })."
        )


@pytest.mark.xdist_group(name="heavy_io")
def test_art1_me_pill_shows_chosen_name_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_art1_name_ui", base_url=ui_harness_base_url, headless=True) as ev:
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            "localStorage.setItem('aurion.entry_done','1');"
            "localStorage.setItem('aurion_onboard_step','done');"
            "localStorage.setItem('aurion.locale','en');"
        )
        # Drive the REAL client entry path: startFreshSession with the
        # entry-flow options shape.
        ev.eval(
            "void startFreshSession({desired_name:'Radek Zkouska', faction_id:'ferrogoth'});"
        )
        shown = ""
        for _ in range(25):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            shown = str(ev.eval(
                "(document.querySelector('#meV')||{textContent:''}).textContent"
            ) or "").strip()
            if "Radek" in shown:
                break
        assert "Radek" in shown, (
            f"CONTRACT art.1 FAIL: after entry with desired_name, the #meV "
            f"pill shows {shown!r} (anonymous fallback) instead of the chosen "
            f"commander name — 'anonymní guest dump' the contract forbids."
        )
