"""C4 — the one soak check.

Every other test starts a fresh world, so the whole suite is structurally blind
to the class of bug that only appears on a days-old world: an append-only store
that grows without a bound (three of those broke the owner's game in one day —
reports/, the wallet ledger, market offers).

This runs a single world forward past the retention window with sustained
ticking and asserts the store that CONTRACT-19b actually capped stays bounded:
the per-tick production_applied reports are pruned to the last DEFAULT_KEEP_TICKS
(120) ticks, so reports/ reaches a steady state instead of growing linearly.
It also spot-checks that price_discovery.jsonl and world.json jobs stay bounded.

Deterministic: fixed seed, no wall-clock. Marked `longrun` (out of the dev lane;
run with `-m longrun` / the full lane). This is the first soak guard — the other
uncapped stores catalogued in docs/APPEND_ONLY_STORES_AUDIT_v1.md (notably
players.json processed_requests) need caps BEFORE they can be soak-asserted, so
they are deliberately not asserted here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command
from game.mvp.reports_retention_v1 import DEFAULT_KEEP_TICKS

_REPORT_RE = re.compile(r"^production_applied_v1_tick_(\d+)_village_.*\.json$")


@pytest.mark.longrun
def test_soak_production_reports_stay_bounded_over_time_v1(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    # season long enough that the soak never trips a season freeze/rotation.
    init_workdir(str(wd), seed=1, season_length_ticks=1_000_000)
    repo_root = Path(__file__).resolve().parents[1]
    contract = str(repo_root / "game" / "contracts" / "game_contract_v0.json")

    write_command(
        str(wd), player_id="p1", command_type="REGISTER",
        payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
        client_request_id="reg1",
    )

    ticks = 2 * int(DEFAULT_KEEP_TICKS) + 80  # 320: well past the 120-tick window
    for _ in range(ticks):
        res = run_tick(str(wd), contract_path=contract)
        assert res.get("status") == "ok"

    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    current_tick = int(world.get("tick") or 0)
    assert current_tick >= ticks, f"soak did not advance ticks (got {current_tick})"

    reports_dir = wd / "reports"
    seen_ticks = set()
    if reports_dir.is_dir():
        for f in reports_dir.iterdir():
            m = _REPORT_RE.match(f.name)
            if m:
                seen_ticks.add(int(m.group(1)))

    assert seen_ticks, "soak produced no production_applied reports — the writer path changed"

    # The cap: nothing older than the retention window survives, and the distinct
    # tick-count is bounded by the window (NOT growing with current_tick).
    oldest = min(seen_ticks)
    margin = 5  # a couple of ticks of prune lag is fine; linear growth is not
    assert current_tick - oldest <= int(DEFAULT_KEEP_TICKS) + margin, (
        f"reports/ not pruned to the retention window: oldest report tick={oldest}, "
        f"current_tick={current_tick}, window={DEFAULT_KEEP_TICKS} — reports/ is growing unbounded"
    )
    assert len(seen_ticks) <= int(DEFAULT_KEEP_TICKS) + margin, (
        f"distinct report ticks {len(seen_ticks)} exceeds the {DEFAULT_KEEP_TICKS}-tick window "
        f"after {ticks} ticks — the CONTRACT-19b cap is not holding under soak"
    )

    # Spot-check other bounded stores.
    pd = wd / "ops" / "price_discovery.jsonl"
    if pd.is_file():
        lines = [ln for ln in pd.read_text(encoding="utf-8").splitlines() if ln.strip()]
        assert len(lines) <= 1000, f"price_discovery.jsonl unbounded: {len(lines)} lines"

    jobs = world.get("jobs")
    if isinstance(jobs, dict):
        assert len(jobs) <= 200, f"world.json jobs unbounded: {len(jobs)}"
