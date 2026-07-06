from __future__ import annotations

import base64
import json
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _loads_b64(payload_b64: str) -> dict:
    raw = base64.b64decode(payload_b64.encode("ascii"))
    return json.loads(raw.decode("utf-8"))


def test_tile_explain_action_cards_cta_variants_include_tactics_v1(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_UI_TILE_REGION_OWNER", "1")
    monkeypatch.setenv("AURION_UI_TILE_REGION_STATUS", "1")
    monkeypatch.setenv("AURION_UI_ACTION_CARDS", "1")
    monkeypatch.setenv("AURION_UI_COMBAT_TACTICS", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(wd)
    seed_demo(wd)

    # Ensure alliances exist (controller/contested logic) and defender has a default defense tactic.
    (wd / "alliances.json").write_text(
        json.dumps({"schema": "alliances_v0", "alliances": {}, "member_of": {"tg_1": "A", "tg_2": "B"}}, sort_keys=True, separators=(",", ":")),
        encoding="utf-8",
    )

    # Give attacker village some troops so CTA is startable.
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vmap = vdoc.get("villages") if isinstance(vdoc.get("villages"), dict) else {}
    for _vid, rec in vmap.items():
        if isinstance(rec, dict) and str(rec.get("owner_id") or "") == "tg_1":
            rec.setdefault("troops", {})
            if isinstance(rec.get("troops"), dict):
                rec["troops"]["militia"] = 7
            break
    (wd / "villages.json").write_text(json.dumps(vdoc, sort_keys=True, separators=(",", ":")), encoding="utf-8")

    pdoc = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    pmap = pdoc.get("players") if isinstance(pdoc.get("players"), dict) else {}
    for _pid, _p in list(pmap.items()):
        if str(_pid) != "tg_1" and isinstance(_p, dict):
            _p["default_defense_tactic"] = "AGGRESSIVE_PUSH"
    (wd / "players.json").write_text(json.dumps(pdoc, sort_keys=True, separators=(",", ":")), encoding="utf-8")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict)

        # Combat tactics context is surfaced when enabled.
        ct = obj.get("combat_tactics")
        assert isinstance(ct, dict)
        assert ct.get("schema") == "tile_combat_tactics_v1"
        # tile_explain may omit village_id for fog-of-war tiles; defender tactic here is best-effort.
        assert ct.get("your_default_defense_tactic") in ("AGGRESSIVE_PUSH", "FORTIFY_DELAY")

        cards = obj.get("action_cards")
        assert isinstance(cards, dict)
        items = cards.get("items")
        assert isinstance(items, list)

        defend = next((it for it in items if isinstance(it, dict) and it.get("id") == "defend_region"), None)
        assert isinstance(defend, dict)
        assert defend.get("can_start") is True

        variants = defend.get("cta_variants")
        assert isinstance(variants, list)
        assert len(variants) >= 2

        p0 = _loads_b64(str(variants[0].get("payload_b64") or ""))
        p1 = _loads_b64(str(variants[1].get("payload_b64") or ""))
        assert p0.get("attacker_tactic") in ("AGGRESSIVE_PUSH", "FORTIFY_DELAY")
        assert p1.get("attacker_tactic") in ("AGGRESSIVE_PUSH", "FORTIFY_DELAY")
        assert p0.get("attacker_tactic") != p1.get("attacker_tactic")
        assert p0.get("defender_tactic") in ("AGGRESSIVE_PUSH", "FORTIFY_DELAY")
        assert p1.get("defender_tactic") in ("AGGRESSIVE_PUSH", "FORTIFY_DELAY")
