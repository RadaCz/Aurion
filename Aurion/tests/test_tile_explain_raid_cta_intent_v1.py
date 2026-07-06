from __future__ import annotations

import base64
import json
import os
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _decode_payload(payload_b64: str) -> dict:
    raw = base64.b64decode(payload_b64.encode("ascii"))
    obj = json.loads(raw.decode("utf-8"))
    assert isinstance(obj, dict)
    return obj


def test_tile_explain_raid_cta_sets_intent_raid_v1(tmp_path: Path) -> None:
    """Raid CTAs must set payload.intent='raid' because the engine keys off intent (not UI mode)."""
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    # Place player on enemy village tile.
    ppath = wd / "players.json"
    pdoc = json.loads(ppath.read_text(encoding="utf-8"))
    pdoc["players"]["tg_1"]["x"] = 5
    pdoc["players"]["tg_1"]["y"] = 0
    ppath.write_text(json.dumps(pdoc, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")

    # Ensure deterministic troops exist.
    vpath = wd / "villages.json"
    vdoc = json.loads(vpath.read_text(encoding="utf-8"))
    vdoc["villages"]["v_001"]["troops"] = {"militia": 3}
    vpath.write_text(json.dumps(vdoc, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")

    # Also validate action_cards raid CTA when enabled.
    os.environ["AURION_UI_ACTION_CARDS"] = "1"

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=5&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict) and bool(obj.get("ok"))

        na = obj.get("next_action")
        assert isinstance(na, dict)
        cta = na.get("cta")
        assert isinstance(cta, dict)
        payload_b64 = str(cta.get("payload_b64") or "")
        assert payload_b64
        payload = _decode_payload(payload_b64)
        assert payload.get("intent") == "raid"

        cards = obj.get("action_cards")
        assert isinstance(cards, dict)
        items = cards.get("items")
        assert isinstance(items, list)
        # find the first card that has a CTA
        found = False
        for it in items:
            if not isinstance(it, dict):
                continue
            cta2 = it.get("cta")
            if not isinstance(cta2, dict):
                continue
            pb = str(cta2.get("payload_b64") or "")
            if not pb:
                continue
            payload2 = _decode_payload(pb)
            assert payload2.get("intent") == "raid"
            found = True
            break
        assert found
