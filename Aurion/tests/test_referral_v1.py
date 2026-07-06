"""Tests for studio/referral_v1.py — referral code generation, redemption, stats."""
from __future__ import annotations

import tempfile
from pathlib import Path

from studio.referral_v1 import (
    get_or_create_code,
    referrer_for_code,
    redeem_referral_code,
    get_referral_stats,
    list_all_referrals,
)


def test_code_is_deterministic() -> None:
    """Same user_id always produces the same code."""
    with tempfile.TemporaryDirectory() as d:
        c1 = get_or_create_code(d, "alice")
        c2 = get_or_create_code(d, "alice")
    assert c1 == c2
    assert len(c1) == 8


def test_different_users_get_different_codes() -> None:
    with tempfile.TemporaryDirectory() as d:
        ca = get_or_create_code(d, "alice")
        cb = get_or_create_code(d, "bob")
    assert ca != cb


def test_code_resolves_back_to_owner() -> None:
    with tempfile.TemporaryDirectory() as d:
        code = get_or_create_code(d, "alice")
        owner = referrer_for_code(d, code)
    assert owner == "alice"


def test_referrer_for_unknown_code_is_none() -> None:
    with tempfile.TemporaryDirectory() as d:
        assert referrer_for_code(d, "0000dead") is None


def test_successful_redemption() -> None:
    with tempfile.TemporaryDirectory() as d:
        code = get_or_create_code(d, "alice")
        result = redeem_referral_code(d, code, "bob")
    assert result["ok"] is True
    assert result["referrer_id"] == "alice"
    assert result["already_redeemed"] is False


def test_duplicate_redemption_is_ok_but_flagged() -> None:
    """Second redemption by the same referred user returns already_redeemed=True."""
    with tempfile.TemporaryDirectory() as d:
        code = get_or_create_code(d, "alice")
        redeem_referral_code(d, code, "bob")
        result2 = redeem_referral_code(d, code, "bob")
    assert result2["ok"] is True
    assert result2["already_redeemed"] is True
    assert result2["reward_granted"] is False


def test_self_referral_rejected() -> None:
    with tempfile.TemporaryDirectory() as d:
        code = get_or_create_code(d, "alice")
        result = redeem_referral_code(d, code, "alice")
    assert result["ok"] is False
    assert result["reason"] == "self_referral_not_allowed"


def test_invalid_code_rejected() -> None:
    with tempfile.TemporaryDirectory() as d:
        result = redeem_referral_code(d, "notacode", "bob")
    assert result["ok"] is False
    assert "invalid_referral_code" in result.get("reason", "")


def test_reward_callback_called_on_first_redemption() -> None:
    rewards = []

    def callback(workdir, referrer_id, referred_id):
        rewards.append((referrer_id, referred_id))

    with tempfile.TemporaryDirectory() as d:
        code = get_or_create_code(d, "alice")
        result = redeem_referral_code(d, code, "charlie", reward_callback=callback)

    assert result["reward_granted"] is True
    assert rewards == [("alice", "charlie")]


def test_reward_callback_not_called_on_duplicate() -> None:
    rewards = []

    def callback(workdir, referrer_id, referred_id):
        rewards.append((referrer_id, referred_id))

    with tempfile.TemporaryDirectory() as d:
        code = get_or_create_code(d, "alice")
        redeem_referral_code(d, code, "dave", reward_callback=callback)
        redeem_referral_code(d, code, "dave", reward_callback=callback)

    assert len(rewards) == 1  # only first redemption triggers callback


def test_failing_callback_doesnt_break_redemption() -> None:
    def bad_callback(workdir, referrer_id, referred_id):
        raise RuntimeError("simulated failure")

    with tempfile.TemporaryDirectory() as d:
        code = get_or_create_code(d, "alice")
        result = redeem_referral_code(d, code, "eve", reward_callback=bad_callback)

    # Redemption is still recorded; reward_granted=False
    assert result["ok"] is True
    assert result["reward_granted"] is False


def test_get_referral_stats_counts_correctly() -> None:
    with tempfile.TemporaryDirectory() as d:
        code = get_or_create_code(d, "alice")
        redeem_referral_code(d, code, "bob")
        redeem_referral_code(d, code, "charlie")
        stats = get_referral_stats(d, "alice")

    assert stats["ok"] is True
    assert stats["code"] == code
    assert stats["referrals_count"] == 2
    assert set(stats["referred_users"]) == {"bob", "charlie"}


def test_list_all_referrals() -> None:
    with tempfile.TemporaryDirectory() as d:
        get_or_create_code(d, "alice")
        get_or_create_code(d, "bob")
        code = get_or_create_code(d, "alice")
        redeem_referral_code(d, code, "charlie")
        listing = list_all_referrals(d)

    assert listing["ok"] is True
    assert listing["total_codes"] >= 2
    assert listing["total_redemptions"] == 1


def test_multiple_referees_each_only_counted_once() -> None:
    """Each new user can only be referred once (no double-counting)."""
    with tempfile.TemporaryDirectory() as d:
        code_a = get_or_create_code(d, "alice")
        code_b = get_or_create_code(d, "bob")
        redeem_referral_code(d, code_a, "frank")
        # Frank tries to also use bob's code — should be flagged as already redeemed
        result2 = redeem_referral_code(d, code_b, "frank")

    assert result2["ok"] is True
    assert result2["already_redeemed"] is True
