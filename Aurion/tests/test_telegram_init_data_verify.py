from __future__ import annotations

import json
import hashlib
import hmac
import urllib.parse

import pytest

from clients.game_api.telegram_auth import verify_init_data


def _make_init_data(bot_token: str, user_obj: dict, extra: dict | None = None) -> str:
    payload = {
        "auth_date": "1700000000",
        "query_id": "AAEAAAEAAA",
        "user": json.dumps(user_obj, separators=(",", ":"), ensure_ascii=False),
    }
    if extra:
        payload.update(extra)

    pairs = []
    for k in sorted(payload.keys()):
        pairs.append(f"{k}={payload[k]}")
    data_check_string = "\n".join(pairs).encode("utf-8")

    secret_key = hashlib.sha256(bot_token.encode("utf-8")).digest()
    calc_hash = hmac.new(secret_key, data_check_string, hashlib.sha256).hexdigest()

    payload_with_hash = dict(payload)
    payload_with_hash["hash"] = calc_hash
    return urllib.parse.urlencode(payload_with_hash)


def test_verify_init_data_ok():
    bot_token = "12345:TEST_TOKEN"
    init_data = _make_init_data(bot_token, {"id": 777, "first_name": "Alice"})
    parsed = verify_init_data(init_data, bot_token)
    assert "user" in parsed
    u = json.loads(parsed["user"])
    assert u["id"] == 777


def test_verify_init_data_fails_if_user_changed():
    bot_token = "12345:TEST_TOKEN"
    init_data = _make_init_data(bot_token, {"id": 777, "first_name": "Alice"})
    # tamper: change user without recomputing hash
    parsed = urllib.parse.parse_qs(init_data, strict_parsing=True)
    parsed["user"] = [json.dumps({"id": 778, "first_name": "Alice"}, separators=(",", ":"), ensure_ascii=False)]
    tampered = urllib.parse.urlencode({k: v[0] for k, v in parsed.items()})
    with pytest.raises(ValueError):
        verify_init_data(tampered, bot_token)
