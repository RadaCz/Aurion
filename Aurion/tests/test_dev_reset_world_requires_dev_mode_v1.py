"""Security regression: POST /api/game/dev/reset_world must not be on the public surface.

reset_world deterministically wipes and re-inits the workdir. Every other /api/game/dev/*
route is gated by dev mode; reset_world historically was not, so on the public hosted-alpha
surface (AURION_PUBLIC_MODE=1, AURION_DEV_MODE off) anyone could destroy world state.

Contract: blocked (403 dev_only) when public mode is on OR dev mode is off; allowed only as a
local dev tool (public off + dev on). Matches the "debug/destructive endpoints must not be
public" requirement of the hosted-alpha ops review.
"""

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _init(wd: Path) -> None:
    init_workdir(str(wd), seed=1, season_length_ticks=1000)


def test_reset_world_blocked_in_public_mode(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("AURION_PUBLIC_MODE", "1")
    monkeypatch.delenv("AURION_DEV_MODE", raising=False)
    wd = tmp_path / "wd"
    _init(wd)
    assert (wd / "world.json").exists()

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, data, _h = http_json(
            "127.0.0.1", port, "POST", "/api/game/dev/reset_world",
            body={"player_id": "guest", "client_request_id": "t_probe"},
        )
    assert st == 403, f"reset_world must 403 on the public surface, got {st}: {data}"
    assert isinstance(data, dict) and data.get("error") == "dev_only"
    # The guard runs before any filesystem mutation: world.json is untouched.
    assert (wd / "world.json").exists(), "public reset_world must not wipe the workdir"


def test_reset_world_blocked_when_dev_mode_off(tmp_path: Path, monkeypatch):
    # Even off the public surface, the route is a dev tool — off without dev mode.
    monkeypatch.delenv("AURION_PUBLIC_MODE", raising=False)
    monkeypatch.delenv("AURION_DEV_MODE", raising=False)
    wd = tmp_path / "wd"
    _init(wd)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, data, _h = http_json(
            "127.0.0.1", port, "POST", "/api/game/dev/reset_world",
            body={"player_id": "guest", "client_request_id": "t_probe"},
        )
    assert st == 403, f"reset_world must 403 without dev mode, got {st}: {data}"
    assert (wd / "world.json").exists()


# NOTE: the "guard opens in local dev mode" direction is intentionally NOT asserted here.
# When the guard opens, reset_world performs a full destructive workdir wipe + re-init, which
# exceeds the test HTTP client timeout and (via retry-on-timeout) re-triggers the wipe — a
# flaky, destructive probe. The security contract (blocked on the public surface) is covered
# by the two tests above and by tests/test_public_surface_exposure_gate_v1.py; that the guard
# opens in local dev (AURION_DEV_MODE=1, not public) is verified out-of-band (_is_dev_mode()
# is True for "1") and by the Classic UI's local reset button.
