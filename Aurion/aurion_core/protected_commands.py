"""Protected command guard.

Some commands are inherently dangerous (admin/dev only). This module provides
an allowlist of such commands so the system can enforce additional security
requirements.

Rules (MVP):
  - Protected commands MUST be signed (requires ops/secrets/command_hmac.key).
  - API endpoints that enqueue protected commands should also require an
    admin token; this is enforced at the web layer.

This module is intentionally small and deterministic.
"""

from __future__ import annotations

from typing import FrozenSet


# MVP: keep this list tiny and explicitly reviewed.
DEFAULT_PROTECTED_COMMANDS: FrozenSet[str] = frozenset(
    {
        "DEV_RESET_HERO",
        "WORKDIR_REPAIR",
    }
)


def is_protected_command(command_type: str) -> bool:
    return str(command_type) in DEFAULT_PROTECTED_COMMANDS
