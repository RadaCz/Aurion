"""RateLimiter (clients/game_api/service_layers/ops_policy.py) had ZERO test
coverage anywhere in the repo despite existing since before this session
(confirmed by grep -- no test file references RateLimiter or .allow()).

Also confirmed by grep: `_RATE_LIMITER = RateLimiter()` in service.py is
instantiated but its .allow() is never called anywhere in the codebase --
the rate limiter is NOT wired into any live request path. This test locks
the CLASS's own logic (correct today, on inspection) so it's trustworthy
whenever it does get wired in; it does not claim enforcement is active
today. See .agents/fable/PLAN.md for the "not yet wired" finding.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from clients.game_api.service_layers.ops_policy import RateLimiter

pytestmark = [pytest.mark.product]


def _write_policy(wd: Path, rate_limit: dict) -> None:
    ops_dir = wd / "ops"
    ops_dir.mkdir(parents=True, exist_ok=True)
    (ops_dir / "policy.json").write_text(
        json.dumps({"rate_limit": rate_limit}), encoding="utf-8")


def test_no_policy_file_allows_everything(tmp_path):
    rl = RateLimiter()
    for _ in range(1000):
        assert rl.allow(tmp_path, "k") is True


def test_disabled_rate_limit_allows_everything(tmp_path):
    _write_policy(tmp_path, {"enabled": False, "per_minute": 1})
    rl = RateLimiter()
    for _ in range(50):
        assert rl.allow(tmp_path, "k") is True


def test_enabled_blocks_after_per_minute_threshold(tmp_path):
    _write_policy(tmp_path, {"enabled": True, "per_minute": 3})
    rl = RateLimiter()
    results = [rl.allow(tmp_path, "k") for _ in range(5)]
    assert results == [True, True, True, False, False], (
        "the 4th and 5th call within the same window must be rejected "
        "once per_minute=3 is reached"
    )


def test_keys_are_independent(tmp_path):
    _write_policy(tmp_path, {"enabled": True, "per_minute": 1})
    rl = RateLimiter()
    assert rl.allow(tmp_path, "player_a") is True
    assert rl.allow(tmp_path, "player_a") is False
    # a different key must not be affected by player_a's bucket
    assert rl.allow(tmp_path, "player_b") is True


def test_per_minute_is_clamped_to_sane_bounds(tmp_path):
    _write_policy(tmp_path, {"enabled": True, "per_minute": 999999})
    rl = RateLimiter()
    results = [rl.allow(tmp_path, "k") for _ in range(601)]
    assert results.count(False) >= 1, (
        "per_minute must be clamped (max 600) even if the policy file "
        "requests something absurd"
    )


def test_rejected_calls_do_not_consume_extra_budget(tmp_path):
    """A rejected attempt must not itself occupy a budget slot -- only
    successful (allowed) calls should count toward the window."""
    _write_policy(tmp_path, {"enabled": True, "per_minute": 2})
    rl = RateLimiter()
    assert rl.allow(tmp_path, "k") is True
    assert rl.allow(tmp_path, "k") is True
    assert rl.allow(tmp_path, "k") is False
    assert rl.allow(tmp_path, "k") is False
    assert len(rl._bucket["k"]) == 2, (
        "rejected calls must not grow the tracked window beyond the real "
        "allowed count"
    )
