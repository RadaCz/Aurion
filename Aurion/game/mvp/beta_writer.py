"""Small config helpers for beta session bootstrap.

This module intentionally does NOT implement game logic. It only provides
static, deterministic defaults used by the web UI /api/game/session/start flow.
"""

from __future__ import annotations


def read_beta_starter_pack() -> dict:
    """Return deterministic starter-pack defaults.

    The engine enforces the actual rules; these values are UI-friendly defaults.
    """

    return {
        "default_faction_id": "HUMAN",
        "nickname_prefix": "Guest",
        "village_name_prefix": "Village",
    }


def read_beta_default_faction_id() -> str:
    return "HUMAN"
