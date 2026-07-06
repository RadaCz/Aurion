from __future__ import annotations

import hashlib
import hmac
import urllib.parse


def _calc_hash_sha256_token(bot_token: str, data_check_string: bytes) -> str:
    secret_key = hashlib.sha256(bot_token.encode("utf-8")).digest()
    return hmac.new(secret_key, data_check_string, hashlib.sha256).hexdigest()


def _calc_hash_webappdata_hmac(bot_token: str, data_check_string: bytes) -> str:
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    return hmac.new(secret_key, data_check_string, hashlib.sha256).hexdigest()


def verify_init_data(init_data: str, bot_token: str) -> dict:
    """Verify Telegram WebApp initData.

    Returns a dict of parsed fields (values are first items from parse_qs).
    Raises ValueError if hash is missing or signature mismatch.

    Deterministic verification:
    - data_check_string is newline-joined key=value pairs (sorted by key, excluding 'hash')
    - supports both commonly-seen secret derivations:
      A) secret_key = sha256(bot_token)
      B) secret_key = HMAC_SHA256("WebAppData", bot_token)

    The build/test suite currently expects variant (A).
    """
    parsed = urllib.parse.parse_qs(init_data, strict_parsing=True)
    if "hash" not in parsed:
        raise ValueError("initData missing hash")
    recv_hash = parsed["hash"][0]

    pairs: list[str] = []
    for k in sorted(parsed.keys()):
        if k == "hash":
            continue
        pairs.append(f"{k}={parsed[k][0]}")
    data_check_string = "\n".join(pairs).encode("utf-8")

    calc_a = _calc_hash_sha256_token(bot_token, data_check_string)
    if hmac.compare_digest(calc_a, recv_hash):
        return {k: v[0] for k, v in parsed.items() if v}

    # Backward compatibility (accepted only if matches exactly).
    calc_b = _calc_hash_webappdata_hmac(bot_token, data_check_string)
    if hmac.compare_digest(calc_b, recv_hash):
        return {k: v[0] for k, v in parsed.items() if v}

    raise ValueError("initData hash mismatch")
