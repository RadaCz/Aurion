from __future__ import annotations

import base64
import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests.test_tile_explain_village_panel_v1 import _get_tile_explain, _register_player


def _contract_path() -> str:
    return str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")


def test_village_panel_build_section_gate_and_order_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    contract = _contract_path()

    # Scenario A: legacy build disabled => build section still exists (canonical), legacy gate affects only command type VILLAGE_BUILD_START.
    monkeypatch.setenv("AURION_DISABLE_LEGACY_BUILD", "1")
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "0")

    wd_a = tmp_path / "a"
    wd_a.mkdir()
    init_workdir(str(wd_a), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd_a)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")
    run_tick(str(wd_a), contract_path=contract)

    with start_game_api_server(workdir=str(wd_a)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    assert str(panel.get("schema") or "") == "village_panel_v2"
    sections = panel.get("sections")
    assert isinstance(sections, list)
    kinds = [s.get("kind") for s in sections if isinstance(s, dict)]
    # Canonical prefix for player-facing UX.
    assert kinds[:2] == ["next_action", "recent_reports"]
    # Relative order invariants (future-proof against new sections).
    req = ["upgrade", "build", "research", "alchemy"]
    idx = {k: kinds.index(k) for k in req}
    assert idx["upgrade"] < idx["build"] < idx["research"] < idx["alchemy"]

    build_sec = [s for s in sections if isinstance(s, dict) and s.get("kind") == "build"][0]
    opts = build_sec.get("options")
    assert isinstance(opts, list)
    keys = [str(o.get("key") or "") for o in opts if isinstance(o, dict)]
    assert keys == sorted(keys)
    active = build_sec.get("active")
    assert isinstance(active, dict)
    assert isinstance(active.get("active"), bool)

    # Scenario B: legacy build enabled => same canonical panel order.
    monkeypatch.setenv("AURION_DISABLE_LEGACY_BUILD", "0")
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "1")

    wd_b = tmp_path / "b"
    wd_b.mkdir()
    init_workdir(str(wd_b), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd_b)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")
    run_tick(str(wd_b), contract_path=contract)

    with start_game_api_server(workdir=str(wd_b)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    sections = panel.get("sections")
    assert isinstance(sections, list)
    kinds = [s.get("kind") for s in sections if isinstance(s, dict)]
    assert kinds[:2] == ["next_action", "recent_reports"]
    req = ["upgrade", "build", "research", "alchemy"]
    idx = {k: kinds.index(k) for k in req}
    assert idx["upgrade"] < idx["build"] < idx["research"] < idx["alchemy"]

