"""Command signing (MVP HMAC) for deterministic, auditable command ingestion.

This module is ops-scoped:
  - secrets live in ops/secrets (never in truth hash)
  - signing/verification is optional and non-breaking

Command format:
  {
    "type": "SOME_COMMAND",
    ...,
    "client_request_id": "...",
    "sig": "hex-hmac"              # optional
  }

Signature = HMAC-SHA256(key, canonical_json(command_without_sig)).hexdigest()

If no key exists, signing and verification are skipped.
If a key exists and command has a sig, verification is enforced by the tick
runner (invalid commands are ignored and logged to ops).
"""

from __future__ import annotations

import hmac
import json
import hashlib
from pathlib import Path
from typing import Any, Dict, Optional

from .canonical_json import canonical_dumps


KEY_REL_PATH = Path("ops") / "secrets" / "command_hmac.key"



def require_signature_policy(workdir: Path) -> bool:
    """Return True if ops policy requires signed commands.

    Policy lives in ops/policy.json (ops-scoped, not truth).
    If missing or invalid => False.
    """
    try:
        p = Path(workdir) / "ops" / "policy.json"
        if not p.exists():
            return False
        obj = json.loads(p.read_text(encoding="utf-8"))
        return bool(obj.get("require_command_sig", False))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False


def load_hmac_key(workdir: Path) -> Optional[bytes]:
    """Load command HMAC key from ops/secrets.

    Returns None if key is not configured.
    """
    p = (workdir / KEY_REL_PATH)
    if not p.exists():
        return None
    raw = p.read_bytes()
    # Allow simple text keys; strip whitespace.
    raw = raw.strip()
    return raw or None


def _canonical_for_signing(cmd: Dict[str, Any]) -> bytes:
    """Canonical bytes for signing/verifying: command without 'sig'."""
    tmp = dict(cmd)
    tmp.pop("sig", None)
    return canonical_dumps(tmp).encode("utf-8")


def sign_command(cmd: Dict[str, Any], key: bytes) -> str:
    """Return hex HMAC signature for the command."""
    msg = _canonical_for_signing(cmd)
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def attach_signature_if_possible(workdir: Path, cmd: Dict[str, Any]) -> Dict[str, Any]:
    """Attach 'sig' if key exists. Never mutates the input dict."""
    key = load_hmac_key(workdir)
    if not key:
        return dict(cmd)
    out = dict(cmd)
    out["sig"] = sign_command(out, key)
    return out


def verify_command_if_applicable(workdir: Path, cmd: Dict[str, Any]) -> bool:
    """Verify cmd signature if configured.

    Rules:
      - If no key configured: return True.
      - If policy requires signature but no key configured: return True (cannot enforce).
      - If key configured and policy requires signature: signature MUST be present and valid.
      - If key configured and policy does NOT require signature: missing sig => True; present sig => must match.
    """
    key = load_hmac_key(workdir)
    if not key:
        return True
    require_sig = require_signature_policy(workdir)
    sig = cmd.get("sig")
    if require_sig and not sig:
        return False
    if not sig:
        return True
    expected = sign_command(cmd, key)
    # Constant-time compare.
    return hmac.compare_digest(str(sig), expected)
