from __future__ import annotations

import json
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_tile_explain_action_cards_omitted_when_disabled_v1(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("AURION_UI_ACTION_CARDS", raising=False)
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(wd)
    seed_demo(wd)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict)
        assert obj.get("ok") is True
        assert "action_cards" not in obj


def test_tile_explain_action_cards_present_when_enabled_v1(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_UI_TILE_REGION_OWNER", "1")
    monkeypatch.setenv("AURION_UI_TILE_REGION_STATUS", "1")
    monkeypatch.setenv("AURION_UI_ACTION_CARDS", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(wd)
    seed_demo(wd)

    # Seed alliances so relation/controller can be computed deterministically.
    alliances_p = wd / "alliances.json"
    alliances_doc = {
        "schema": "alliances_v0",
        "alliances": {},
        "member_of": {"tg_1": "A", "tg_2": "B"},
    }
    alliances_p.write_text(
        json.dumps(alliances_doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        encoding="utf-8",
    )

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict)
        cards = obj.get("action_cards")
        assert isinstance(cards, dict)
        assert cards.get("schema") == "tile_action_cards_v1"
        items = cards.get("items")
        assert isinstance(items, list)

        # Player is in alliance A, so onboarding card should not be present.
        ids = [str(it.get("id") or "") for it in items if isinstance(it, dict)]
        assert "join_alliance" not in ids

        # Controller relation should produce a defend_region CTA when an enemy village exists in the region.
        defend = None
        for it in items:
            if isinstance(it, dict) and it.get("id") == "defend_region":
                defend = it
                break
        assert isinstance(defend, dict)
        assert defend.get("can_start") in (True, False)
        # Demo seed may have 0 troops; CTA must be fail-closed when not startable.
        if defend.get("can_start") is True:
            cta = defend.get("cta")
            assert isinstance(cta, dict)
            assert cta.get("command_type") == "ATTACK"
            assert isinstance(cta.get("payload_b64"), str) and str(cta.get("payload_b64") or "")
        else:
            assert defend.get("cta") is None
