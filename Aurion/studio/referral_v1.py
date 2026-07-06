"""Referral system v1 — invite-code-based user acquisition with reward tracking.

Design
------
- Every registered user gets a personal referral code (deterministic, 8 chars).
- New users may register with a referral code; the referrer is credited.
- Storage: <workdir>/_auth/referrals.json  (deterministic JSON, no timestamps)
- Rewards are tracked as a counter; actual in-game item grants happen at the
  game layer via the reward hook (see redeem_referral_code → reward_callback).

File format:
    {
      "schema": "referrals_v1",
      "codes": { "<code>": "<referrer_user_id>" },
      "redemptions": [
        { "code": "<code>", "referrer_id": "<uid>", "referred_id": "<uid>", "reward_granted": true }
      ]
    }
"""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps


_AUTH_DIR = "_auth"
_REFERRALS_FILE = "referrals.json"

# Keys awarded to referrer per successful referral (in-game dungeon keys).
REFERRAL_REWARD_KEYS = 1


def _referrals_path(base_workdir: str) -> str:
    return os.path.join(base_workdir, _AUTH_DIR, _REFERRALS_FILE)


def _sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _atomic_write(path: str, obj: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(canonical_dumps(obj) + "\n")
    os.replace(tmp, path)


def _load(base_workdir: str) -> dict:
    p = _referrals_path(base_workdir)
    if not os.path.isfile(p):
        return {"schema": "referrals_v1", "codes": {}, "redemptions": []}
    try:
        with open(p, "r", encoding="utf-8") as f:
            obj = json.load(f)
        if not isinstance(obj, dict):
            return {"schema": "referrals_v1", "codes": {}, "redemptions": []}
        if not isinstance(obj.get("codes"), dict):
            obj["codes"] = {}
        if not isinstance(obj.get("redemptions"), list):
            obj["redemptions"] = []
        obj["schema"] = "referrals_v1"
        return obj
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        return {"schema": "referrals_v1", "codes": {}, "redemptions": []}


def _save(base_workdir: str, data: dict) -> None:
    _atomic_write(_referrals_path(base_workdir), data)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_or_create_code(base_workdir: str, user_id: str) -> str:
    """Return the user's referral code, creating it if needed.

    Code is deterministic: sha256("referral_code:" + user_id)[:8].
    Idempotent — calling this twice returns the same code.
    """
    code = _sha256_hex("referral_code:" + str(user_id))[:8]
    data = _load(base_workdir)
    if code not in data["codes"]:
        data["codes"][code] = str(user_id)
        _save(base_workdir, data)
    return code


def referrer_for_code(base_workdir: str, code: str) -> Optional[str]:
    """Return the user_id who owns the given referral code, or None."""
    if not code or not isinstance(code, str):
        return None
    data = _load(base_workdir)
    return data["codes"].get(str(code).strip().lower())


def redeem_referral_code(
    base_workdir: str,
    code: str,
    new_user_id: str,
    *,
    reward_callback: Any = None,
) -> Dict[str, Any]:
    """Record a referral redemption and optionally trigger a reward.

    Args:
        base_workdir: workdir with _auth/
        code: the referral code used during registration
        new_user_id: the newly-registered user's ID
        reward_callback: optional callable(base_workdir, referrer_id, referred_id)
                         called when redemption is fresh (not a duplicate)

    Returns:
        {ok, referrer_id, already_redeemed, reward_granted}
    """
    code = str(code or "").strip().lower()
    new_user_id = str(new_user_id or "").strip()

    if not code or not new_user_id:
        return {"ok": False, "reason": "missing_code_or_user_id"}

    data = _load(base_workdir)
    referrer_id = data["codes"].get(code)
    if not referrer_id:
        return {"ok": False, "reason": "invalid_referral_code", "code": code}

    if referrer_id == new_user_id:
        return {"ok": False, "reason": "self_referral_not_allowed"}

    # Check for duplicate redemption by this new user.
    already = any(
        r.get("referred_id") == new_user_id
        for r in data["redemptions"]
        if isinstance(r, dict)
    )
    if already:
        return {"ok": True, "referrer_id": referrer_id, "already_redeemed": True, "reward_granted": False}

    reward_granted = False
    if callable(reward_callback):
        try:
            reward_callback(base_workdir, referrer_id, new_user_id)
            reward_granted = True
        except (OSError, ValueError, TypeError, KeyError, AssertionError, RuntimeError):
            reward_granted = False

    data["redemptions"].append({
        "code": code,
        "referrer_id": referrer_id,
        "referred_id": new_user_id,
        "reward_granted": reward_granted,
    })
    _save(base_workdir, data)

    return {"ok": True, "referrer_id": referrer_id, "already_redeemed": False, "reward_granted": reward_granted}


def get_referral_stats(base_workdir: str, user_id: str) -> Dict[str, Any]:
    """Return referral stats for a user.

    Returns:
        {code, referrals_count, rewards_granted, referred_users}
    """
    uid = str(user_id or "").strip()
    if not uid:
        return {"ok": False, "reason": "missing_user_id"}

    code = get_or_create_code(base_workdir, uid)
    data = _load(base_workdir)

    redemptions: List[dict] = [
        r for r in data.get("redemptions", [])
        if isinstance(r, dict) and r.get("referrer_id") == uid
    ]

    return {
        "ok": True,
        "code": code,
        "referrals_count": len(redemptions),
        "rewards_granted": sum(1 for r in redemptions if r.get("reward_granted")),
        "referred_users": [r["referred_id"] for r in redemptions],
    }


def list_all_referrals(base_workdir: str) -> Dict[str, Any]:
    """Admin view: return all codes and redemptions."""
    data = _load(base_workdir)
    return {
        "ok": True,
        "total_codes": len(data.get("codes", {})),
        "total_redemptions": len(data.get("redemptions", [])),
        "codes": data.get("codes", {}),
        "redemptions": data.get("redemptions", []),
    }
