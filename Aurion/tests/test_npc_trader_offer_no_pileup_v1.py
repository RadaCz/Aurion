"""C1 — the NPC trader offer must rotate, not pile up (the launch outage 2026-07-22).

`ensure_npc_trader_offer` already skips a reusable OPEN+non-expired offer, but a
TTL-expired offer keeps status OPEN until an accept touches it (lazy expiry), and
`market.create_offer`'s cap counts EVERY status=="OPEN" offer. So across TTL
cycles the NPC trader accumulates stale-but-OPEN offers up to
max_offers_per_player, and the next seed dies with MarketError('offer_cap_reached')
— which is what took beta/start down on every POST.

Fail-first: pre-fix this raises offer_cap_reached around cycle 10. Post-fix the
trader reaps its own TTL-expired offers before minting, so it holds exactly one
live offer forever and never hits the cap.

Also a duplicate/replay guard: two ensures at the same tick return the same live
offer and never mint a second (this writes market state, so exactly-once matters).
"""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir
from game.mvp.market_npc_offer_v1 import ensure_npc_trader_offer, NPC_TRADER_ID

_TTL = 200  # world_config market.offer_ttl_ticks default


def _set_tick(wd: Path, t: int) -> None:
    w = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    w["tick"] = int(t)
    (wd / "world.json").write_text(json.dumps(w, sort_keys=True) + "\n", encoding="utf-8")


def _npc_open_live(wd: Path, now: int) -> list:
    m = json.loads((wd / "market.json").read_text(encoding="utf-8"))
    out = []
    for off in (m.get("offers") or {}).values():
        if not isinstance(off, dict):
            continue
        if str(off.get("creator_id") or "") != NPC_TRADER_ID:
            continue
        if str(off.get("status") or "") != "OPEN":
            continue
        if int(off.get("expires_tick") or 0) > int(now):
            out.append(off)
    return out


def test_npc_trader_offer_does_not_pile_up_across_ttl_cycles_v1(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1)

    cycles = 15  # > market.max_offers_per_player (10): pre-fix hits the cap here
    last_tick = 0
    for cycle in range(cycles):
        last_tick = cycle * (_TTL + 1)  # each cycle starts after the prior offer's TTL
        _set_tick(wd, last_tick)
        # Pre-fix, this raises MarketError('offer_cap_reached') once the cap fills.
        oid = ensure_npc_trader_offer(str(wd), world_seed=1)
        assert oid, f"cycle {cycle}: ensure returned no offer id"

    live = _npc_open_live(wd, now=last_tick)
    assert len(live) == 1, (
        f"NPC trader must hold exactly ONE live offer, not pile up; got {len(live)} "
        f"after {cycles} TTL cycles (stale OPEN offers were never reaped)"
    )


def test_ensure_npc_trader_offer_is_idempotent_within_a_tick_v1(tmp_path: Path) -> None:
    """Duplicate/replay: two ensures at the same tick return the same live offer
    and never mint a second (exactly-once — this writes market state)."""
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1)
    _set_tick(wd, 10)

    a = ensure_npc_trader_offer(str(wd), world_seed=1)
    b = ensure_npc_trader_offer(str(wd), world_seed=1)
    assert a == b, f"replay minted a different offer: {a!r} vs {b!r}"
    assert len(_npc_open_live(wd, now=10)) == 1, "replay must not create a second live offer"
