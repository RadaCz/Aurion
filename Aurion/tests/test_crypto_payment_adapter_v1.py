"""Tests for CryptoPaymentAdapter — no network calls, fully deterministic."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from studio.payments.adapters import CryptoPaymentAdapter, get_adapter, PaymentResult


# ---------------------------------------------------------------------------
# process() — intent creation
# ---------------------------------------------------------------------------

def test_crypto_adapter_dev_mode_no_address() -> None:
    """Returns PENDING_CONFIGURATION when no merchant address is configured."""
    with tempfile.TemporaryDirectory() as d:
        adapter = CryptoPaymentAdapter()
        with patch.dict(os.environ, {"CRYPTO_PAYMENT_ADDRESS": ""}):
            result = adapter.process(d, "order_001", {"amount_cents": 2900})
    assert result["status"] == "PENDING_CONFIGURATION"
    assert result["adapter"] == "crypto"


def test_crypto_adapter_creates_intent_file() -> None:
    """Writes a deterministic intent JSON file under payments/intents/."""
    with tempfile.TemporaryDirectory() as d:
        adapter = CryptoPaymentAdapter()
        env = {
            "CRYPTO_PAYMENT_ADDRESS": "0xDeAdBeEf" + "0" * 32,
            "CRYPTO_PAYMENT_NETWORK": "polygon",
            "CRYPTO_PAYMENT_TOKEN": "USDC",
            "CRYPTO_TOKEN_USD_RATE": "1.0",
            "CRYPTO_TOKEN_DECIMALS": "6",
        }
        with patch.dict(os.environ, env):
            result = adapter.process(d, "order_002", {"amount_cents": 2900})

        # Assertions inside `with` so the temp dir still exists.
        assert result["status"] == "AWAITING_PAYMENT"
        intent_path = Path(d) / "payments" / "intents" / "crypto_order_002.json"
        assert intent_path.exists()
        intent = json.loads(intent_path.read_text(encoding="utf-8"))
        assert intent["schema"] == "crypto_payment_intent_v1"
        assert intent["order_id"] == "order_002"
        assert intent["token"] == "USDC"
        assert intent["network"] == "polygon"
        assert intent["amount_cents"] == 2900
        # $29.00 at rate 1.0, decimals 6 → 29.0 USDC → 29_000_000 units
        assert intent["amount_token_units"] == 29_000_000


def test_crypto_adapter_idempotent() -> None:
    """Calling process() twice returns the same intent (idempotent)."""
    with tempfile.TemporaryDirectory() as d:
        adapter = CryptoPaymentAdapter()
        env = {"CRYPTO_PAYMENT_ADDRESS": "0x" + "a" * 40, "CRYPTO_TOKEN_USD_RATE": "1.0", "CRYPTO_TOKEN_DECIMALS": "6"}
        with patch.dict(os.environ, env):
            r1 = adapter.process(d, "order_003", {"amount_cents": 1000})
            r2 = adapter.process(d, "order_003", {"amount_cents": 1000})
    assert r1["intent_id"] == r2["intent_id"]
    assert r1["status"] == r2["status"]


def test_crypto_adapter_memo_deterministic() -> None:
    """Memo is deterministic from order_id (same input → same 8-char hex)."""
    memo1 = CryptoPaymentAdapter._memo_for_order("test_order")
    memo2 = CryptoPaymentAdapter._memo_for_order("test_order")
    assert memo1 == memo2
    assert len(memo1) == 8
    assert all(c in "0123456789abcdef" for c in memo1)


def test_crypto_adapter_token_units_usdc() -> None:
    """$29.00 at 1.0 rate, 6 decimals = 29_000_000 units."""
    units = CryptoPaymentAdapter._calc_token_units(2900, "USDC", 1.0, 6)
    assert units == 29_000_000


def test_crypto_adapter_token_units_eth_rate() -> None:
    """$29.00 at ETH rate 2900 USD/ETH, 18 decimals → 0.01 ETH → 1e16 units."""
    units = CryptoPaymentAdapter._calc_token_units(2900, "ETH", 2900.0, 18)
    # 29 / 2900 = 0.01 ETH → 0.01 * 1e18 = 1e16
    assert units == int(0.01 * 10**18)


def test_crypto_adapter_registered_in_registry() -> None:
    """get_adapter('crypto') returns a CryptoPaymentAdapter."""
    adapter = get_adapter("crypto")
    assert isinstance(adapter, CryptoPaymentAdapter)


# ---------------------------------------------------------------------------
# verify_onchain() — without network
# ---------------------------------------------------------------------------

def test_verify_onchain_no_rpc_returns_no_rpc() -> None:
    """Without RPC URL, verify_onchain returns NO_RPC (not an exception)."""
    with tempfile.TemporaryDirectory() as d:
        # Create an intent first
        CryptoPaymentAdapter()
        intent_path = Path(d) / "payments" / "intents" / "crypto_ord1.json"
        intent_path.parent.mkdir(parents=True, exist_ok=True)
        intent_path.write_text(
            json.dumps({"order_id": "ord1", "status": "AWAITING_PAYMENT",
                        "address": "0xabc", "amount_token_units": 100, "memo": "abcd1234"}),
            encoding="utf-8",
        )
        with patch.dict(os.environ, {"CRYPTO_PAYMENT_RPC_URL": ""}):
            result = CryptoPaymentAdapter.verify_onchain(d, "ord1", "0xtxhash")
    assert result["ok"] is False
    assert result["status"] == "NO_RPC"


def test_verify_onchain_no_intent_returns_no_intent() -> None:
    """Returns NO_INTENT when the intent file doesn't exist."""
    with tempfile.TemporaryDirectory() as d:
        with patch.dict(os.environ, {"CRYPTO_PAYMENT_RPC_URL": ""}):
            result = CryptoPaymentAdapter.verify_onchain(d, "nonexistent", "0xtxhash")
    assert result["ok"] is False
    assert result["status"] == "NO_INTENT"


def test_verify_onchain_already_paid() -> None:
    """Returns ALREADY_PAID immediately if intent is already marked PAID."""
    with tempfile.TemporaryDirectory() as d:
        intent_path = Path(d) / "payments" / "intents" / "crypto_ord2.json"
        intent_path.parent.mkdir(parents=True, exist_ok=True)
        intent_path.write_text(
            json.dumps({"order_id": "ord2", "status": "PAID"}),
            encoding="utf-8",
        )
        result = CryptoPaymentAdapter.verify_onchain(d, "ord2", "0xtxhash")
    assert result["ok"] is True
    assert result["status"] == "ALREADY_PAID"


# ---------------------------------------------------------------------------
# handle_notify() — mark PAID flow
# ---------------------------------------------------------------------------

def test_handle_notify_marks_paid_when_already_paid_intent() -> None:
    """handle_notify on an already-PAID intent returns ok=True."""
    with tempfile.TemporaryDirectory() as d:
        intent_path = Path(d) / "payments" / "intents" / "crypto_ord3.json"
        intent_path.parent.mkdir(parents=True, exist_ok=True)
        intent_path.write_text(
            json.dumps({"order_id": "ord3", "status": "PAID"}),
            encoding="utf-8",
        )
        result = CryptoPaymentAdapter.handle_notify(d, "ord3", "0xhash123")
    assert result["ok"] is True
    assert result["order_id"] == "ord3"


def test_handle_notify_fails_cleanly_without_rpc() -> None:
    """handle_notify without RPC and without PAID intent returns ok=False (not exception)."""
    with tempfile.TemporaryDirectory() as d:
        intent_path = Path(d) / "payments" / "intents" / "crypto_ord4.json"
        intent_path.parent.mkdir(parents=True, exist_ok=True)
        intent_path.write_text(
            json.dumps({"order_id": "ord4", "status": "AWAITING_PAYMENT",
                        "address": "0xabc", "amount_token_units": 100, "memo": "aabbccdd"}),
            encoding="utf-8",
        )
        with patch.dict(os.environ, {"CRYPTO_PAYMENT_RPC_URL": ""}):
            result = CryptoPaymentAdapter.handle_notify(d, "ord4", "0xhash456")
    assert result["ok"] is False
    assert result["status"] == "NO_RPC"
