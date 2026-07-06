"""Tests for the real StripeAdapter (urllib-based, no external stripe SDK)."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
import time

import pytest

from studio.payments.adapters import (
    StripeAdapter,
    _stripe_verify_webhook,
)


# ---------------------------------------------------------------------------
# _stripe_verify_webhook — pure HMAC logic, no network
# ---------------------------------------------------------------------------

def _make_sig_header(payload_bytes: bytes, secret: str, timestamp: str = "1700000000") -> str:
    """Build a valid Stripe-Signature header for testing."""
    signed = (timestamp + ".").encode("ascii") + payload_bytes
    sig = hmac.new(
        key=secret.encode("utf-8"),
        msg=signed,
        digestmod=hashlib.sha256,
    ).hexdigest()
    return f"t={timestamp},v1={sig}"


def test_stripe_verify_webhook_valid():
    secret = "whsec_testabcdef1234567890"
    event = {"type": "payment_intent.succeeded", "data": {"object": {"id": "pi_xxx"}}}
    payload = json.dumps(event).encode("utf-8")
    sig_header = _make_sig_header(payload, secret)

    result = _stripe_verify_webhook(payload, sig_header, secret)
    assert result["type"] == "payment_intent.succeeded"


def test_stripe_verify_webhook_invalid_sig_raises():
    secret = "whsec_correct"
    payload = b'{"type":"test"}'
    bad_header = "t=1700000000,v1=badbadbadbadbadbadbadbadbadbadbadbadbadbadbadbadbadbadbadbad"
    with pytest.raises(ValueError, match="signature_invalid"):
        _stripe_verify_webhook(payload, bad_header, secret)


def test_stripe_verify_webhook_missing_v1_raises():
    payload = b'{"type":"test"}'
    with pytest.raises(ValueError, match="no_v1_signature"):
        _stripe_verify_webhook(payload, "t=1700000000", "secret")


def test_stripe_verify_webhook_multiple_sigs_one_valid():
    """Stripe sometimes sends multiple v1 values; any valid one should pass."""
    secret = "whsec_multi"
    payload = b'{"type":"ping"}'
    ts = "1700000001"
    signed = (ts + ".").encode("ascii") + payload
    good_sig = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    header = f"t={ts},v1=deadbeef00000000000000000000000000000000000000000000000000000000,v1={good_sig}"
    result = _stripe_verify_webhook(payload, header, secret)
    assert result["type"] == "ping"


# ---------------------------------------------------------------------------
# StripeAdapter.process() — no-network paths
# ---------------------------------------------------------------------------

def test_stripe_adapter_raises_without_key(tmp_path):
    adapter = StripeAdapter()
    env_before = os.environ.pop("STRIPE_SECRET_KEY", None)
    err = None
    try:
        adapter.process(str(tmp_path), "order_test_01", {})
    except ValueError as e:
        err = e
    finally:
        if env_before is not None:
            os.environ["STRIPE_SECRET_KEY"] = env_before
    assert err is not None
    assert "STRIPE_SECRET_KEY" in str(err)


def test_stripe_adapter_returns_cached_intent(tmp_path):
    """When intent file already exists, process() returns cached result without HTTP call."""
    adapter = StripeAdapter()
    order_id = "cached_order_001"
    intents_dir = tmp_path / "payments" / "intents"
    intents_dir.mkdir(parents=True)
    intent_file = intents_dir / f"stripe_{order_id}.json"
    intent_data = {
        "order_id": order_id,
        "intent_id": "pi_cached_123",
        "client_secret": "pi_cached_123_secret_xyz",
        "status": "REQUIRES_PAYMENT",
        "adapter": "stripe",
        "amount_cents": 2900,
        "currency": "usd",
    }
    intent_file.write_text(json.dumps(intent_data), encoding="utf-8")

    # No STRIPE_SECRET_KEY needed — returns cached result immediately
    os.environ["STRIPE_SECRET_KEY"] = "sk_test_dummy"
    result = None
    err = None
    try:
        result = adapter.process(str(tmp_path), order_id, {})
    except Exception as e:
        err = e
    finally:
        os.environ.pop("STRIPE_SECRET_KEY", None)

    assert err is None, str(err)
    assert result is not None
    assert result["status"] == "REQUIRES_PAYMENT"
    assert result["intent_id"] == "pi_cached_123"
    assert result["note"] == "pi_cached_123_secret_xyz"
    assert result["adapter"] == "stripe"


def test_stripe_adapter_id():
    assert StripeAdapter.adapter_id == "stripe"


# ---------------------------------------------------------------------------
# StripeAdapter.handle_webhook() — no-network paths
# ---------------------------------------------------------------------------

def test_stripe_webhook_raises_without_webhook_secret(tmp_path):
    env_before = os.environ.pop("STRIPE_WEBHOOK_SECRET", None)
    err = None
    try:
        StripeAdapter.handle_webhook(str(tmp_path), b'{}', "t=0,v1=x")
    except ValueError as e:
        err = e
    finally:
        if env_before is not None:
            os.environ["STRIPE_WEBHOOK_SECRET"] = env_before
    assert err is not None
    assert "STRIPE_WEBHOOK_SECRET" in str(err)


def test_stripe_webhook_payment_intent_succeeded_marks_paid(tmp_path):
    """Full webhook flow: valid signature → payment_intent.succeeded → PAID file written."""
    secret = "whsec_test_succeeded_flow"
    order_id = "webhook_order_77"
    event = {
        "type": "payment_intent.succeeded",
        "data": {"object": {
            "id": "pi_test_77",
            "amount_received": 2900,
            "metadata": {"order_id": order_id, "adapter": "stripe"},
        }},
    }
    payload = json.dumps(event).encode("utf-8")
    sig_header = _make_sig_header(payload, secret)

    # Pre-create intent file so the "update status" branch runs
    intents_dir = tmp_path / "payments" / "intents"
    intents_dir.mkdir(parents=True)
    intent_file = intents_dir / f"stripe_{order_id}.json"
    intent_file.write_text(json.dumps({
        "order_id": order_id, "intent_id": "pi_test_77", "status": "REQUIRES_PAYMENT",
    }), encoding="utf-8")

    os.environ["STRIPE_WEBHOOK_SECRET"] = secret
    result = None
    err = None
    try:
        result = StripeAdapter.handle_webhook(str(tmp_path), payload, sig_header)
    except Exception as e:
        err = e
    finally:
        os.environ.pop("STRIPE_WEBHOOK_SECRET", None)

    assert err is None, str(err)
    assert result is not None
    assert result["ok"] is True
    assert result["order_id"] == order_id
    assert result["event_type"] == "payment_intent.succeeded"
    assert result["amount_usd"] == pytest.approx(29.0)

    # PAID marker file must exist
    paid_file = tmp_path / "payments" / f"{order_id}.json"
    assert paid_file.exists(), "PAID marker file must be written"
    paid_data = json.loads(paid_file.read_text(encoding="utf-8"))
    assert paid_data["status"] == "PAID"
    assert paid_data["adapter"] == "stripe"

    # Intent file must be updated to PAID
    updated_intent = json.loads(intent_file.read_text(encoding="utf-8"))
    assert updated_intent["status"] == "PAID"


def test_stripe_webhook_other_event_returns_ok_no_order(tmp_path):
    """Non-payment events should be acknowledged without writing files."""
    secret = "whsec_other_event"
    event = {"type": "customer.subscription.updated", "data": {"object": {}}}
    payload = json.dumps(event).encode("utf-8")
    sig_header = _make_sig_header(payload, secret)

    os.environ["STRIPE_WEBHOOK_SECRET"] = secret
    result = None
    err = None
    try:
        result = StripeAdapter.handle_webhook(str(tmp_path), payload, sig_header)
    except Exception as e:
        err = e
    finally:
        os.environ.pop("STRIPE_WEBHOOK_SECRET", None)

    assert err is None, str(err)
    assert result["ok"] is True
    assert result["order_id"] is None
    assert result["amount_usd"] == 0.0


def test_stripe_webhook_bad_signature_raises(tmp_path):
    secret = "whsec_correct_key"
    payload = b'{"type":"payment_intent.succeeded"}'
    bad_header = "t=1700000000,v1=" + "0" * 64

    os.environ["STRIPE_WEBHOOK_SECRET"] = secret
    err = None
    try:
        StripeAdapter.handle_webhook(str(tmp_path), payload, bad_header)
    except ValueError as e:
        err = e
    finally:
        os.environ.pop("STRIPE_WEBHOOK_SECRET", None)

    assert err is not None
    assert "signature_invalid" in str(err)


def test_stripe_adapter_no_import_stripe():
    """StripeAdapter must not import the external stripe SDK anywhere."""
    import inspect
    src = inspect.getsource(StripeAdapter)
    assert "import stripe" not in src, \
        "StripeAdapter must use stdlib urllib, not the external stripe package"


def test_stripe_verify_webhook_no_import_stripe():
    """Webhook verifier must not import the external stripe SDK."""
    import inspect
    src = inspect.getsource(_stripe_verify_webhook)
    assert "import stripe" not in src
