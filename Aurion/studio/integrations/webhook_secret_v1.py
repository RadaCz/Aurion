"""Shared webhook-secret loader (N1_REAL_N8N_LOCAL_BRIDGE).

One secret, one file, loaded identically by both sides of the bridge:
- the n8n container environment (AURION_STUDIO_WEBHOOK_SECRET),
- the Aurion Studio pilot process (AURION_STUDIO_WEBHOOK_SECRET).

The secret lives OUTSIDE the repository (default
../_aurion_work_root/secrets/studio_n8n_webhook_secret.txt, overridable via
AURION_STUDIO_WEBHOOK_SECRET_FILE). Its value is never returned to callers
that only need the fingerprint, never logged and never committed.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SECRET_FILE = REPO_ROOT.parent / "_aurion_work_root" / "secrets" / "studio_n8n_webhook_secret.txt"

MIN_LEN = 32


def secret_file() -> Path:
    override = os.environ.get("AURION_STUDIO_WEBHOOK_SECRET_FILE", "").strip()
    return Path(override) if override else DEFAULT_SECRET_FILE


def load_secret() -> Optional[str]:
    """Return the secret value, or None when it is unavailable / too weak.

    Preference order: an already-set AURION_STUDIO_WEBHOOK_SECRET env var
    (so a configured process wins), then the protected file. Never logs.
    """
    env = os.environ.get("AURION_STUDIO_WEBHOOK_SECRET", "").strip()
    if len(env) >= MIN_LEN:
        return env
    p = secret_file()
    try:
        val = p.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return val if len(val) >= MIN_LEN else None


def fingerprint() -> str:
    """Short, non-reversible fingerprint for reports/UI. Empty when absent."""
    val = load_secret()
    if not val:
        return ""
    return hashlib.sha256(val.encode("utf-8")).hexdigest()[:12]


def is_configured() -> bool:
    return load_secret() is not None
