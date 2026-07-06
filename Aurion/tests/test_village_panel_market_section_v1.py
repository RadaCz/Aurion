from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.wallet import append_wallet_event
from tests._helpers.game_api_server import start_game_api_server
from tests.test_tile_explain_village_panel_v1 import _get_tile_explain, _register_player


def _contract_path() -> str:
    return str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")


def test_village_panel_market_section_present_and_sorted_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = _contract_path()

    # Register player at (0,0) so they have a village.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="mkt_reg_1")
    run_tick(str(wd), contract_path=contract)

    # Give player GOLD so at least one offer is buyable.
    append_wallet_event(
        str(wd),
        event={"schema": "wallet_event_v1", "tx_id": "mint_gold_p1", "from": "mint", "to": "p1", "amount": {"GOLD": 50}},
    )

    # Seed hero market offers in unsorted order.
    hero_market = {
        "schema": "hero_market_v1",
        "schema_version": 1,
        "seq": 1,
        "offers": [
            {"offer_id": "o2", "price": {"currency": "GOLD", "amount": 30}},
            {"offer_id": "o1", "price": {"currency": "GOLD", "amount": 10}},
            {"offer_id": "o3", "price": {"currency": "GOLD", "amount": 30}},
        ],
    }
    (wd / "hero_market.json").write_text(json.dumps(hero_market, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Panel must include market section and sort offers deterministically.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="p1", x=0, y=0)
    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    assert str(panel.get("schema") or "") == "village_panel_v2"
    sections = panel.get("sections")
    assert isinstance(sections, list)

    msec = None
    for s in sections:
        if isinstance(s, dict) and str(s.get("kind") or "") == "market":
            msec = s
            break
    assert isinstance(msec, dict)
    assert str(msec.get("schema") or "") == "village_panel_market_v1"
    items = msec.get("items")
    assert isinstance(items, list)
    assert len(items) == 3

    # Sorted by price asc, then offer_id asc.
    ids = [str(it.get("offer_id") or "") for it in items if isinstance(it, dict)]
    assert ids == ["o1", "o2", "o3"]

    # Buyability is consistent with wallet GOLD.
    i0 = items[0]
    assert isinstance(i0, dict)
    assert bool(i0.get("can_buy")) is True
    cta0 = i0.get("cta")
    assert isinstance(cta0, dict)
    assert str(cta0.get("command_type") or "") == "HERO_MARKET_BUY"
    assert isinstance(cta0.get("payload_b64"), str) and str(cta0.get("payload_b64") or "")

    # Expensive offer cannot be bought with 50? Actually 30 is buyable; add one more check by reducing gold.
    append_wallet_event(
        str(wd),
        event={"schema": "wallet_event_v1", "tx_id": "spend_gold_p1", "from": "p1", "to": "sink", "amount": {"GOLD": 45}},
    )
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data2 = _get_tile_explain(port=port, player_id="p1", x=0, y=0)
    hint2 = data2.get("village_state_hint")
    assert isinstance(hint2, dict)
    panel2 = hint2.get("village_panel")
    assert isinstance(panel2, dict)
    msec2 = [s for s in (panel2.get("sections") or []) if isinstance(s, dict) and s.get("kind") == "market"][0]
    items2 = msec2.get("items")
    assert isinstance(items2, list)
    # Now GOLD=5, so all offers are not buyable and must be fail-closed (cta None, hint non-empty).
    for it in items2:
        assert isinstance(it, dict)
        assert bool(it.get("can_buy")) is False
        assert it.get("cta") is None
        hh = str(it.get("human_hint") or "").strip()
        assert hh
