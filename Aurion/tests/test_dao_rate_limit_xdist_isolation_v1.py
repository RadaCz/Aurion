"""D5 — Rate-limit workdir isolation regression (hotfix 598 / xdist fix).

In parallel test runs (pytest-xdist), each worker uses a different tmp workdir.
Before the fix, rate-limit buckets were keyed only by player_id, so worker A
could exhaust the limit for worker B's player.  After the fix the key includes a
hash of the workdir.

This test verifies that two different workdirs produce isolated rate-limit
buckets for the same player_id.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path


def _load_service():
    # Import without starting a server
    if "clients.game_api.service" in sys.modules:
        return sys.modules["clients.game_api.service"]
    return importlib.import_module("clients.game_api.service")


def test_rate_limit_isolated_per_workdir(tmp_path: Path, monkeypatch) -> None:
    # Autouse conftest disables rate limits for HTTP burst tests; re-enable here.
    monkeypatch.delenv("AURION_DISABLE_RATE_LIMIT", raising=False)
    svc = _load_service()

    wd_a = str(tmp_path / "worker_a")
    wd_b = str(tmp_path / "worker_b")
    player = "test_player_xdist"

    # saturate rate limit in workdir A (limit_per_sec=5 by default, tick=0)
    svc._set_rate_limit_context(current_tick=99, tick_interval_seconds=1.0,
                                session_token="", workdir=wd_a)
    for _ in range(5):
        svc._rate_limit(player)

    result_a = svc._rate_limit(player)
    assert result_a == "rate_limited", (
        "Workdir A should be rate-limited after 5 calls"
    )

    # workdir B must NOT be affected
    svc._set_rate_limit_context(current_tick=99, tick_interval_seconds=1.0,
                                session_token="", workdir=wd_b)
    result_b = svc._rate_limit(player)
    assert result_b is None, (
        f"Workdir B should NOT be rate-limited (got {result_b!r}). "
        "Rate-limit keys must be namespaced by workdir."
    )
