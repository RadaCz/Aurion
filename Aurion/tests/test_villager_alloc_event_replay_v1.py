from __future__ import annotations

import json
import tempfile
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def _enable_villagers(td: str) -> None:
    cfg_p = Path(td, "world_config.json")
    cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
    vill = cfg.get("villagers") if isinstance(cfg.get("villagers"), dict) else {}
    vill["enabled"] = True
    cfg["villagers"] = vill
    cfg_p.write_text(json.dumps(cfg, sort_keys=True) + "\n", encoding="utf-8")


def _owned_village_id(td: str, owner: str) -> str:
    villages = json.loads(Path(td, "villages.json").read_text(encoding="utf-8"))
    vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
    for k in sorted(vmap.keys()):
        v = vmap.get(k)
        if isinstance(v, dict) and str(v.get("owner_id") or "") == owner:
            return str(k)
    return ""


def test_villager_alloc_updated_event_does_not_freeze_ticks_v1() -> None:
    """VILLAGER_ALLOCATE must not poison the tick loop.

    The command emits VILLAGER_ALLOC_UPDATED. If apply_event has no handler it
    raises GameError('unknown_event_type'), the cursor never advances, and every
    subsequent tick replays the same event and crashes forever (world freeze).
    """
    with tempfile.TemporaryDirectory() as td:
        init_workdir(td, seed=7, season_length_ticks=10)
        seed_demo(td)
        _enable_villagers(td)

        vid = _owned_village_id(td, "tg_1")
        assert vid

        res = write_command(
            td,
            player_id="tg_1",
            command_type="VILLAGER_ALLOCATE",
            payload={"village_id": vid, "alloc": {"wood": 10, "clay": 10, "iron": 10, "food": 70}},
            client_request_id="alloc_food_heavy",
        )
        assert res.get("status") == "ok"

        # Tick that consumes the command and emits VILLAGER_ALLOC_UPDATED.
        r1 = run_tick(td, "")
        tick_after_1 = json.loads(Path(td, "world.json").read_text(encoding="utf-8")).get("tick")

        # The poison manifests on the FOLLOWING tick(s) as the event replays.
        r2 = run_tick(td, "")
        r3 = run_tick(td, "")
        world = json.loads(Path(td, "world.json").read_text(encoding="utf-8"))
        tick_after_3 = world.get("tick")

        # Tick must keep advancing (no freeze).
        assert isinstance(tick_after_1, int) and isinstance(tick_after_3, int)
        assert tick_after_3 > tick_after_1, f"tick froze: {tick_after_1} -> {tick_after_3}"

        # The event was emitted and acknowledged, not left crashing.
        events = [json.loads(ln) for ln in Path(td, "events.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
        assert any(str(e.get("type") or "") == "VILLAGER_ALLOC_UPDATED" for e in events)

        # Allocation state persisted (truth-only mutation from the command handler).
        vmap = json.loads(Path(td, "villages.json").read_text(encoding="utf-8"))["villages"]
        alloc = ((vmap.get(vid) or {}).get("villagers") or {}).get("alloc_milli") or {}
        assert int(alloc.get("food") or 0) == 700
