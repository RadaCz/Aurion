"""GOV-01: ops/governance endpoints must return JSON, never crash the connection.

Regression for two AttributeError crashes in clients/game_api/service.py that
closed the connection (RemoteDisconnected) instead of returning JSON:

  GET /api/game/ops/summary  used self._workdir  -> now self._get_workdir()
  GET /api/ops/events_since   used self._query    -> now parse_qs(u.query)
                              and self._workdir   -> now self._get_workdir()

No public/ops endpoint may answer with a dropped connection.
"""

from __future__ import annotations

import os

import pytest

pytestmark = [pytest.mark.api, pytest.mark.gate, pytest.mark.contract]


def _boot_and_get(workdir, path, *, headers=None, public=False, ops_key="k" * 40):
    from game.mvp.tick_runner import init_workdir
    from tests._helpers.game_api_server import start_game_api_server
    from tests._helpers.http_client import http_json

    init_workdir(str(workdir), seed=1, season_length_ticks=1000)
    saved = {k: os.environ.get(k) for k in ("AURION_PUBLIC_MODE", "AURION_OPS_API_KEY")}
    if public:
        os.environ["AURION_PUBLIC_MODE"] = "1"
        os.environ["AURION_OPS_API_KEY"] = ops_key
    try:
        with start_game_api_server(workdir=str(workdir)) as (_h, port):
            return http_json("127.0.0.1", port, "GET", path, headers=headers)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_ops_summary_returns_json_not_crash(tmp_path) -> None:
    st, obj, _ = _boot_and_get(tmp_path, "/api/game/ops/summary")
    assert st == 200, (st, obj)
    assert isinstance(obj, dict) and obj.get("schema") == "ops_summary_v2"


def test_ops_events_since_returns_json_not_crash(tmp_path) -> None:
    st, obj, _ = _boot_and_get(tmp_path, "/api/ops/events_since?cursor=0&limit=5")
    assert st == 200, (st, obj)
    assert isinstance(obj, dict) and obj.get("schema") == "ops_events_since_v1"
    for k in ("cursor", "next_cursor", "has_more", "events"):
        assert k in obj, f"missing {k} in events_since response"


def test_ops_endpoints_survive_public_mode(tmp_path) -> None:
    # Must still answer with JSON (not a dropped connection) under public mode.
    st1, o1, _ = _boot_and_get(tmp_path / "a", "/api/game/ops/summary", public=True)
    assert st1 == 200 and isinstance(o1, dict), (st1, o1)
    # events_since is ops-key gated in public mode (parity with /api/ops/outbox_since;
    # see tools.public_surface_exposure_gate_v1). With the key it returns JSON 200; the
    # no-key 403 path is covered by the exposure gate. Either way: JSON, never a drop.
    st2, o2, _ = _boot_and_get(
        tmp_path / "b", "/api/ops/events_since?cursor=0&limit=3", public=True,
        headers={"X-Aurion-API-Key": "k" * 40},
    )
    assert st2 == 200 and isinstance(o2, dict), (st2, o2)
    st3, o3, _ = _boot_and_get(tmp_path / "c", "/api/ops/events_since?cursor=0&limit=3", public=True)
    assert st3 == 403 and isinstance(o3, dict), (st3, o3)  # blocked without the ops key, still JSON
