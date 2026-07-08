"""Scout operations (slice 2): a scout is consumed on send and risked on the map.

Pure + deterministic. No wall-clock, no unseeded RNG, stable ordering. The
tick_runner monolith only calls these hooks; all the logic lives here.

Three responsibilities:
  - consume_scouts / credit_survivors: move scouts out of a village on send and
    back in on return (exactly-once is enforced by the caller's idempotent
    command + the TRAVELING->DONE status transition).
  - defense_band / band_loss_pct: map a target's defense to one of four risk
    bands (none 0%, weak 10%, medium 25%, strong 40%).
  - scout_loss_roll: per-scout survival from sha256(seed + event_id + idx),
    reducible by the "Scouts I" research (loss_reduction_milli).

Honesty invariant: when every scout dies the caller emits NO intel — that is the
risk. This module never invents defense numbers.
"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, Optional, Tuple

SCOUT_KEY = "scout"

# Defense band -> per-scout loss chance in percent (owner-approved final curve).
_BAND_LOSS_PCT: Dict[str, int] = {"none": 0, "weak": 10, "medium": 25, "strong": 40}
# Occupied target with no usable defense estimate -> treat as weak (10%).
_DEFAULT_OCCUPIED_BAND = "weak"


def band_loss_pct(band: str) -> int:
    return int(_BAND_LOSS_PCT.get(str(band or _DEFAULT_OCCUPIED_BAND), 10))


def defense_band(*, occupied: bool, strength: Optional[int]) -> str:
    """Map a target's defender strength to a risk band.

    - unoccupied tile -> "none" (no defenders, 0% loss)
    - occupied but strength unknown -> "weak" (the brief's default)
    - occupied with strength -> weak (<6) / medium (<15) / strong (>=15)
    """
    if not occupied:
        return "none"
    if strength is None:
        return _DEFAULT_OCCUPIED_BAND
    s = int(strength)
    if s <= 0:
        return "none"
    if s < 6:
        return "weak"
    if s < 15:
        return "medium"
    return "strong"


def target_strength(*, occupied_by: Any, npc_tier: Optional[int] = None,
                     rival_troops: Optional[Dict[str, Any]] = None) -> Optional[int]:
    """Deterministic defender strength for a scouted target (pure mapping).

    The monolith only reads world state (who occupies the tile, the npc tier, the
    rival's troops); this turns it into a strength number for the risk band.
    """
    if not occupied_by:
        return None
    if npc_tier is not None:
        t = int(npc_tier)
        return 5 if t <= 1 else (12 if t == 2 else 20)
    if isinstance(rival_troops, dict):
        return (
            int(rival_troops.get("militia", 0) or 0)
            + 2 * int(rival_troops.get("archer", 0) or 0)
            + int(rival_troops.get("scout", 0) or 0)
        )
    return None


def _roll_milli(seed: Any, event_id: str, idx: int) -> int:
    """Deterministic 0..9999 from sha256(seed + event_id + scout_idx).

    Stable across runs/platforms (sha256 of a canonical string). No RNG."""
    payload = f"{seed}|{event_id}|{int(idx)}".encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    return int(digest[:8], 16) % 10000


def scout_loss_roll(
    *,
    seed: Any,
    event_id: str,
    count: int,
    band: str,
    loss_reduction_milli: int = 0,
) -> Tuple[int, int]:
    """Return (survivors, lost) for `count` scouts against `band`.

    Each scout i dies iff its deterministic roll lands under the loss threshold.
    `loss_reduction_milli` scales the threshold down — 500 halves it ("Scouts I").
    """
    n = max(0, int(count))
    threshold = band_loss_pct(band) * 100  # percent -> per-10000
    reduction = max(0, min(1000, int(loss_reduction_milli or 0)))
    if reduction:
        threshold = (threshold * (1000 - reduction)) // 1000
    lost = 0
    for i in range(n):
        if _roll_milli(seed, event_id, i) < threshold:
            lost += 1
    return (n - lost, lost)


def consume_scouts(village: Dict[str, Any], count: int) -> int:
    """Remove up to `count` scouts from a village; return how many were taken.

    The caller must have already guarded >=1 scout available (reject no_scouts)."""
    if not isinstance(village, dict):
        return 0
    troops = village.get("troops")
    if not isinstance(troops, dict):
        troops = {}
        village["troops"] = troops
    have = int(troops.get(SCOUT_KEY, 0) or 0)
    take = max(0, min(int(count), have))
    troops[SCOUT_KEY] = have - take
    return take


def credit_survivors(village: Dict[str, Any], survivors: int) -> None:
    """Return surviving scouts to the village on arrival."""
    if not isinstance(village, dict) or int(survivors) <= 0:
        return
    troops = village.get("troops")
    if not isinstance(troops, dict):
        troops = {}
        village["troops"] = troops
    troops[SCOUT_KEY] = int(troops.get(SCOUT_KEY, 0) or 0) + int(survivors)
