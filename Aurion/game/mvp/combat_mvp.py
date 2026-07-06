"""Combat MVP constants (LOCKED).

Single source of truth for the MVP battle model.
Changing this requires a version bump + updated tests.
"""

from __future__ import annotations

# 🔒 Combat MVP is LOCKED.
COMBAT_MVP_LOCKED: bool = True

# 1 unit: militia (aggregated squad)
HP_PER_UNIT: int = 10
ATK_PER_UNIT: int = 2
DEF_PER_UNIT: int = 1
MORALE_BASE: int = 100
MAX_ROUNDS: int = 3
