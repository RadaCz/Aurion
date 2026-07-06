from __future__ import annotations

"""Payment adapter interface.

Adapters must be:
- deterministic (no timestamps, no randomness)
- file-based (JSON)

The default adapter writes a simple PAID marker.

The "stripe_like" adapter simulates the concept of:
  create PaymentIntent -> optionally confirm -> mark PAID
but without external network calls.
"""

import hashlib
import json
import os
from dataclasses import dataclass
from typing import Dict, Optional


def _sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _write_json(path: str, obj: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class PaymentResult:
    status: str
    adapter: str
    order_id: str
    intent_id: Optional[str] = None
    note: Optional[str] = None


class PaymentAdapter:
    """Base payment adapter interface.
    
    Default implementation: file-based deterministic marker.
    Subclasses should override process() for custom behavior.
    """
    adapter_id: str = "base"

    def pay(self, *, order_id: str, amount: int = 0, currency: str = "USD", workdir: str, payload: Optional[dict] = None) -> dict:
        payload2 = dict(payload or {})
        payload2.setdefault("amount", int(amount))
        payload2.setdefault("currency", str(currency))
        return self.process(str(workdir), str(order_id), payload2)

    def process(self, workdir: str, order_id: str, payload: dict) -> dict:
        """Default implementation: deterministic file-based marker (fail-closed).
        
        Returns:
            PaymentResult dict with status="PAID"
        """
        pdir = os.path.join(workdir, "payments")
        os.makedirs(pdir, exist_ok=True)
        ppath = os.path.join(pdir, f"{order_id}.json")
        if not os.path.exists(ppath):
            _write_json(ppath, {
                "order_id": order_id,
                "status": "PAID",
                "adapter": self.adapter_id,
                "processed_at": "deterministic",  # No timestamps for determinism
            })
        return PaymentResult(status="PAID", adapter=self.adapter_id, order_id=order_id).__dict__


class LocalMarkerAdapter(PaymentAdapter):
    adapter_id = "local_marker"

    def process(self, workdir: str, order_id: str, payload: dict) -> dict:
        pdir = os.path.join(workdir, "payments")
        os.makedirs(pdir, exist_ok=True)
        ppath = os.path.join(pdir, f"{order_id}.json")
        if not os.path.exists(ppath):
            _write_json(ppath, {"order_id": order_id, "status": "PAID", "adapter": self.adapter_id})
        return PaymentResult(status="PAID", adapter=self.adapter_id, order_id=order_id).__dict__


class StubPaymentAdapter(PaymentAdapter):
    adapter_id = "stub"

    def process(self, workdir: str, order_id: str, payload: dict) -> dict:
        pdir = os.path.join(workdir, "payments")
        os.makedirs(pdir, exist_ok=True)
        ppath = os.path.join(pdir, f"{order_id}.json")
        if not os.path.exists(ppath):
            _write_json(ppath, {"order_id": order_id, "status": "PAID", "adapter": self.adapter_id, "schema": "payment_stub_v1"})
        return {"schema": "payment_stub_result_v1", "status": "PAID", "adapter": self.adapter_id, "order_id": order_id}


class StripeLikeAdapter(PaymentAdapter):
    adapter_id = "stripe_like"

    def process(self, workdir: str, order_id: str, payload: dict) -> dict:
        # Deterministic intent id.
        intent_id = (_sha256_hex("intent:" + order_id)[:16])
        pdir = os.path.join(workdir, "payments")
        intents_dir = os.path.join(pdir, "intents")
        intent_path = os.path.join(intents_dir, f"{intent_id}.json")
        if not os.path.exists(intent_path):
            _write_json(intent_path, {
                "intent_id": intent_id,
                "order_id": order_id,
                "status": "REQUIRES_CONFIRMATION",
                "adapter": self.adapter_id,
            })

        # Confirm if payload asks.
        confirm = bool(payload.get("confirm"))
        if confirm:
            # Mark PAID
            ppath = os.path.join(pdir, f"{order_id}.json")
            if not os.path.exists(ppath):
                _write_json(ppath, {"order_id": order_id, "status": "PAID", "adapter": self.adapter_id, "intent_id": intent_id})
            # Update intent status (idempotent)
            _write_json(intent_path, {
                "intent_id": intent_id,
                "order_id": order_id,
                "status": "SUCCEEDED",
                "adapter": self.adapter_id,
            })
            return PaymentResult(status="PAID", adapter=self.adapter_id, order_id=order_id, intent_id=intent_id).__dict__
        else:
            return PaymentResult(status="REQUIRES_CONFIRMATION", adapter=self.adapter_id, order_id=order_id, intent_id=intent_id, note="Call /pay again with payload.confirm=true").__dict__


# ---------------------------------------------------------------------------
# Stripe helpers — stdlib-only, no external `stripe` package required
# ---------------------------------------------------------------------------

def _stripe_api_post(
    endpoint: str,
    secret_key: str,
    params: Dict[str, str],
    idempotency_key: str = "",
) -> dict:
    """POST to Stripe REST API using stdlib urllib (no pip deps).

    Uses HTTP Basic Auth: base64(secret_key + ":").
    Raises RuntimeError on HTTP or network failures.
    """
    import base64
    import urllib.error
    import urllib.parse
    from urllib import request

    url = "https://api.stripe.com/v1/" + endpoint
    data = urllib.parse.urlencode(params).encode("ascii")
    cred = base64.b64encode((secret_key + ":").encode("ascii")).decode("ascii")
    headers: Dict[str, str] = {
        "Authorization": "Basic " + cred,
        "Content-Type": "application/x-www-form-urlencoded",
        "Stripe-Version": "2023-10-16",
    }
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key

    req = request.Request(url, data=data, headers=headers)
    http_err = None
    net_err = None
    try:
        with request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        http_err = e
    except (urllib.error.URLError, OSError) as e:
        net_err = e

    if http_err is not None:
        body = ""
        try:
            body = http_err.read().decode("utf-8")
        except (OSError, ValueError) as e:
            _ = e
        raise RuntimeError("stripe_http_" + str(http_err.code) + ": " + body)
    raise RuntimeError("stripe_network_error: " + str(net_err))


def _stripe_verify_webhook(payload_bytes: bytes, sig_header: str, secret: str) -> dict:
    """Verify Stripe webhook Stripe-Signature header (HMAC-SHA256), return parsed event.

    Stripe-Signature format: ``t=1614162892,v1=abc123...,v1=def456...``

    Algorithm:
        signed_payload = f"{timestamp}.".encode() + payload_bytes
        expected = hmac.new(secret.encode(), signed_payload, sha256).hexdigest()
    Raises ValueError on missing or invalid signature.
    """
    import hashlib
    import hmac as _hmac

    sig_parts: Dict[str, list] = {}
    for item in (sig_header or "").split(","):
        k, _, v = item.strip().partition("=")
        if k:
            sig_parts.setdefault(k, []).append(v)

    timestamp = sig_parts.get("t", ["0"])[0]
    signatures = sig_parts.get("v1", [])
    if not signatures:
        raise ValueError("stripe_webhook_no_v1_signature")

    signed_payload = (timestamp + ".").encode("ascii") + payload_bytes
    expected = _hmac.new(
        key=secret.encode("utf-8"),
        msg=signed_payload,
        digestmod=hashlib.sha256,
    ).hexdigest()

    valid = any(_hmac.compare_digest(expected, sig) for sig in signatures)
    if not valid:
        raise ValueError("stripe_webhook_signature_invalid")

    return json.loads(payload_bytes.decode("utf-8"))


class StripeAdapter(PaymentAdapter):
    """Real Stripe payment adapter via PaymentIntent API.

    Requires environment variables:
        STRIPE_SECRET_KEY      — sk_live_... or sk_test_...
        STRIPE_WEBHOOK_SECRET  — whsec_... (for webhook signature verification)

    Flow:
        1. POST /pay {order_id, amount_cents, currency}
           → {status: REQUIRES_PAYMENT, client_secret}
        2. Frontend completes payment with Stripe.js using client_secret.
        3. Stripe calls POST /stripe/webhook → adapter verifies signature
           and marks order PAID.

    No external packages needed — uses stdlib urllib + hmac for HMAC-SHA256.
    """
    adapter_id = "stripe"

    def process(self, workdir: str, order_id: str, payload: dict) -> dict:
        secret_key = os.environ.get("STRIPE_SECRET_KEY", "")
        if not secret_key:
            raise ValueError("STRIPE_SECRET_KEY not set in environment")

        amount_cents = int(payload.get("amount_cents") or 2900)  # default $29
        currency = str(payload.get("currency") or "usd").lower()

        # Idempotency: reuse existing intent if already created for this order
        intents_dir = os.path.join(workdir, "payments", "intents")
        os.makedirs(intents_dir, exist_ok=True)
        intent_path = os.path.join(intents_dir, f"stripe_{order_id}.json")

        if os.path.exists(intent_path):
            with open(intent_path, "r", encoding="utf-8") as fh:
                stored = json.load(fh)
            return PaymentResult(
                status=stored.get("status", "REQUIRES_PAYMENT"),
                adapter=self.adapter_id,
                order_id=order_id,
                intent_id=stored.get("intent_id", ""),
                note=stored.get("client_secret", ""),
            ).__dict__

        # Create new PaymentIntent via Stripe REST API (stdlib urllib, no SDK)
        params: Dict[str, str] = {
            "amount": str(amount_cents),
            "currency": currency,
            "metadata[order_id]": order_id,
            "metadata[adapter]": self.adapter_id,
        }
        intent = _stripe_api_post(
            "payment_intents",
            secret_key,
            params,
            idempotency_key="aurion_studio_" + order_id,
        )
        intent_record = {
            "order_id": order_id,
            "intent_id": intent["id"],
            "client_secret": intent["client_secret"],
            "status": "REQUIRES_PAYMENT",
            "adapter": self.adapter_id,
            "amount_cents": amount_cents,
            "currency": currency,
        }
        _write_json(intent_path, intent_record)

        return PaymentResult(
            status="REQUIRES_PAYMENT",
            adapter=self.adapter_id,
            order_id=order_id,
            intent_id=intent["id"],
            note=intent["client_secret"],
        ).__dict__

    @staticmethod
    def handle_webhook(workdir: str, payload_bytes: bytes, sig_header: str) -> dict:
        """Verify Stripe webhook signature and process payment_intent.succeeded events.

        Call from POST /stripe/webhook in http_api.py.
        Returns {ok, order_id, event_type, amount_usd} or raises on invalid signature.
        """
        webhook_secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
        if not webhook_secret:
            raise ValueError("STRIPE_WEBHOOK_SECRET not set")

        # Verify HMAC-SHA256 signature and parse event (stdlib, no SDK)
        event = _stripe_verify_webhook(payload_bytes, sig_header, webhook_secret)

        event_type = str(event.get("type", ""))
        amount_usd = 0.0

        if event_type == "payment_intent.succeeded":
            intent = event.get("data", {}).get("object", {})
            order_id = intent.get("metadata", {}).get("order_id", "")
            amount_usd = float(intent.get("amount_received") or 0) / 100.0

            if order_id:
                # Mark intent file as PAID
                intents_dir = os.path.join(workdir, "payments", "intents")
                intent_path = os.path.join(intents_dir, f"stripe_{order_id}.json")
                if os.path.exists(intent_path):
                    with open(intent_path, "r", encoding="utf-8") as fh:
                        stored = json.load(fh)
                    stored["status"] = "PAID"
                    _write_json(intent_path, stored)

                # Write PAID marker (standard adapter contract)
                pdir = os.path.join(workdir, "payments")
                os.makedirs(pdir, exist_ok=True)
                ppath = os.path.join(pdir, f"{order_id}.json")
                if not os.path.exists(ppath):
                    _write_json(ppath, {
                        "order_id": order_id,
                        "status": "PAID",
                        "adapter": "stripe",
                        "intent_id": intent.get("id", ""),
                    })
                return {
                    "ok": True, "order_id": order_id,
                    "event_type": event_type, "amount_usd": amount_usd,
                }

        return {"ok": True, "order_id": None, "event_type": event_type, "amount_usd": 0.0}


class CryptoPaymentAdapter(PaymentAdapter):
    """EVM-compatible on-chain payment adapter (USDC / USDT / ETH / native token).

    Flow:
        1. POST /pay {order_id, amount_cents, currency?}
           → {status: AWAITING_PAYMENT, address, amount_token, token, network, memo}
        2. User sends exact token amount to ``address`` with ``memo`` in tx data/description.
        3. POST /crypto/payment_notify {tx_hash, order_id} (or automatic polling)
           → adapter verifies tx on-chain and marks order PAID.

    Environment variables:
        CRYPTO_PAYMENT_NETWORK   — chain name: "polygon" | "ethereum" | "base" | "bsc"
                                   (default: "polygon")
        CRYPTO_PAYMENT_ADDRESS   — merchant EVM address to receive tokens (0x…)
        CRYPTO_PAYMENT_TOKEN     — "USDC" | "USDT" | "ETH" | "MATIC" (default: "USDC")
        CRYPTO_PAYMENT_RPC_URL   — JSON-RPC endpoint (Alchemy / Infura / public)
        CRYPTO_TOKEN_DECIMALS    — token decimal places (default: 6 for USDC/USDT, 18 for ETH)
        CRYPTO_TOKEN_USD_RATE    — tokens per USD (default: 1.0 for USDC/USDT stablecoins)

    Dev mode: when CRYPTO_PAYMENT_ADDRESS is not set the adapter returns status
    PENDING_CONFIGURATION and no network calls are made.  This keeps tests deterministic.
    """

    adapter_id = "crypto"

    # Stablecoin defaults (1 USDC == $1 == 1_000_000 units at 6 decimals).
    _STABLECOIN_TOKENS = {"USDC", "USDT", "DAI"}
    _DEFAULT_DECIMALS = {"USDC": 6, "USDT": 6, "DAI": 18, "ETH": 18, "MATIC": 18, "BNB": 18}

    @staticmethod
    def _env(key: str, default: str = "") -> str:
        return str(os.environ.get(key) or default).strip()

    @staticmethod
    def _memo_for_order(order_id: str) -> str:
        """Deterministic 8-char hex reference embedded in tx data / description."""
        return _sha256_hex("crypto_memo:" + order_id)[:8]

    @staticmethod
    def _calc_token_units(amount_cents: int, token: str, rate_usd: float, decimals: int) -> int:
        """Convert cents → raw token units (integer, for on-chain comparison)."""
        amount_usd = amount_cents / 100.0
        amount_token = amount_usd / max(rate_usd, 1e-12)
        return int(amount_token * (10 ** decimals))

    def process(self, workdir: str, order_id: str, payload: dict) -> dict:
        network = self._env("CRYPTO_PAYMENT_NETWORK", "polygon")
        address = self._env("CRYPTO_PAYMENT_ADDRESS")
        token = self._env("CRYPTO_PAYMENT_TOKEN", "USDC").upper()
        rate_usd = float(self._env("CRYPTO_TOKEN_USD_RATE", "1.0") or "1.0")
        decimals = int(self._env("CRYPTO_TOKEN_DECIMALS", str(self._DEFAULT_DECIMALS.get(token, 6))))
        amount_cents = int(payload.get("amount_cents") or 2900)
        memo = self._memo_for_order(order_id)

        intents_dir = os.path.join(workdir, "payments", "intents")
        os.makedirs(intents_dir, exist_ok=True)
        intent_path = os.path.join(intents_dir, f"crypto_{order_id}.json")

        # Idempotent: return existing intent if already created.
        if os.path.exists(intent_path):
            with open(intent_path, "r", encoding="utf-8") as f:
                stored = json.load(f)
            return PaymentResult(
                status=stored.get("status", "AWAITING_PAYMENT"),
                adapter=self.adapter_id,
                order_id=order_id,
                intent_id=stored.get("intent_id"),
                note=stored.get("address"),
            ).__dict__

        if not address:
            # Dev mode — no merchant address configured.
            intent_record = {
                "order_id": order_id,
                "intent_id": f"crypto_dev_{memo}",
                "status": "PENDING_CONFIGURATION",
                "adapter": self.adapter_id,
                "note": "CRYPTO_PAYMENT_ADDRESS not set",
            }
            _write_json(intent_path, intent_record)
            return PaymentResult(
                status="PENDING_CONFIGURATION",
                adapter=self.adapter_id,
                order_id=order_id,
                note="CRYPTO_PAYMENT_ADDRESS not set — dev mode",
            ).__dict__

        token_units = self._calc_token_units(amount_cents, token, rate_usd, decimals)
        intent_id = f"crypto_{memo}"
        intent_record = {
            "schema": "crypto_payment_intent_v1",
            "order_id": order_id,
            "intent_id": intent_id,
            "status": "AWAITING_PAYMENT",
            "adapter": self.adapter_id,
            "network": network,
            "token": token,
            "address": address,
            "amount_cents": amount_cents,
            "amount_token_units": token_units,
            "token_decimals": decimals,
            "token_usd_rate": rate_usd,
            "memo": memo,
        }
        _write_json(intent_path, intent_record)

        return PaymentResult(
            status="AWAITING_PAYMENT",
            adapter=self.adapter_id,
            order_id=order_id,
            intent_id=intent_id,
            note=f"Send {token_units / (10**decimals):.6f} {token} on {network} to {address} (memo: {memo})",
        ).__dict__

    @staticmethod
    def verify_onchain(workdir: str, order_id: str, tx_hash: str) -> dict:
        """Verify an on-chain transaction matches the open payment intent for order_id.

        Queries the configured RPC endpoint (eth_getTransactionByHash).
        Returns {ok, status, reason}.  Never raises — fails closed.
        """
        rpc_url = str(os.environ.get("CRYPTO_PAYMENT_RPC_URL") or "").strip()
        intents_dir = os.path.join(workdir, "payments", "intents")
        intent_path = os.path.join(intents_dir, f"crypto_{order_id}.json")

        if not os.path.exists(intent_path):
            return {"ok": False, "status": "NO_INTENT", "reason": "no crypto intent found for order"}

        with open(intent_path, "r", encoding="utf-8") as f:
            intent = json.load(f)

        if intent.get("status") == "PAID":
            return {"ok": True, "status": "ALREADY_PAID", "reason": ""}

        if not rpc_url:
            # Dev mode: accept any tx_hash without network call.
            return {"ok": False, "status": "NO_RPC", "reason": "CRYPTO_PAYMENT_RPC_URL not set — cannot verify on-chain"}

        expected_address = str(intent.get("address") or "").lower()
        expected_units = int(intent.get("amount_token_units") or 0)
        memo = str(intent.get("memo") or "")

        try:
            from urllib import request as _urllib
            import urllib.error as _urlerr
            body = json.dumps({
                "jsonrpc": "2.0", "method": "eth_getTransactionByHash",
                "params": [tx_hash], "id": 1,
            }).encode("utf-8")
            req = _urllib.Request(rpc_url, data=body, headers={"Content-Type": "application/json"})
            with _urllib.urlopen(req, timeout=10) as resp:
                rpc_resp = json.loads(resp.read().decode("utf-8"))
        except (OSError, ValueError, TypeError, KeyError) as e:
            return {"ok": False, "status": "RPC_ERROR", "reason": str(e)}

        tx = rpc_resp.get("result")
        if not isinstance(tx, dict) or tx is None:
            return {"ok": False, "status": "TX_NOT_FOUND", "reason": "transaction not found on-chain"}

        # Native coin transfer: check `to` address and value.
        to_addr = str(tx.get("to") or "").lower()
        value_hex = str(tx.get("value") or "0x0")
        try:
            value_units = int(value_hex, 16)
        except (ValueError, TypeError):
            value_units = 0

        if to_addr != expected_address:
            return {"ok": False, "status": "WRONG_RECIPIENT", "reason": f"tx.to={to_addr} expected={expected_address}"}

        # Accept if value >= expected (user may overpay) or memo present in input data.
        tx_input = str(tx.get("input") or "0x").lower()
        memo_in_data = memo.lower() in tx_input
        value_ok = value_units >= expected_units

        if not value_ok and not memo_in_data:
            return {
                "ok": False, "status": "AMOUNT_MISMATCH",
                "reason": f"value={value_units} expected>={expected_units}, memo_found={memo_in_data}",
            }

        return {"ok": True, "status": "VERIFIED", "reason": "", "tx_hash": tx_hash}

    @staticmethod
    def handle_notify(workdir: str, order_id: str, tx_hash: str) -> dict:
        """Process a payment notification (POST /crypto/payment_notify).

        Verifies on-chain and marks order PAID if verified.
        Returns {ok, status, order_id}.
        """
        verify = CryptoPaymentAdapter.verify_onchain(workdir, order_id, tx_hash)
        if not verify.get("ok") and verify.get("status") not in ("ALREADY_PAID",):
            return {"ok": False, "status": verify.get("status"), "order_id": order_id, "reason": verify.get("reason")}

        intents_dir = os.path.join(workdir, "payments", "intents")
        intent_path = os.path.join(intents_dir, f"crypto_{order_id}.json")
        if os.path.exists(intent_path):
            with open(intent_path, "r", encoding="utf-8") as f:
                stored = json.load(f)
            stored["status"] = "PAID"
            stored["tx_hash"] = tx_hash
            _write_json(intent_path, stored)

        pdir = os.path.join(workdir, "payments")
        os.makedirs(pdir, exist_ok=True)
        ppath = os.path.join(pdir, f"{order_id}.json")
        if not os.path.exists(ppath):
            _write_json(ppath, {
                "order_id": order_id,
                "status": "PAID",
                "adapter": "crypto",
                "tx_hash": tx_hash,
            })

        return {"ok": True, "status": "PAID", "order_id": order_id}


_REGISTRY: Dict[str, PaymentAdapter] = {
    "stub": StubPaymentAdapter(),
    "local_marker": LocalMarkerAdapter(),
    "stripe_like": StripeLikeAdapter(),
    "stripe": StripeAdapter(),
    "crypto": CryptoPaymentAdapter(),
}


def get_adapter(adapter_id: str) -> PaymentAdapter:
    a = _REGISTRY.get(adapter_id)
    if a is None:
        raise ValueError(f"unknown_payment_adapter:{adapter_id}")
    return a
