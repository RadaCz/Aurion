"""CONTRACT std. 6 — status must work on an AGED world (bounded reports IO).

Contract sentence: "Funguje na fresh i rozehraném světě…"

Playtester iteration 3, finding S1: /api/game/status degraded with world
age — 0.1 s fresh, 6.3 s mid-session, 36.6 s after ~2 h — while
/api/health and /map stayed <50 ms. Profile: ~5 000 report-file opens per
poll (quests_v1._count_reports_by_schema re-read the newest 500 files once
per counting quest condition; reports_cli.list_reports_for_player read the
whole directory). Polled every ~3 s that starves the single-process stack
and eventually kills the session (audits died mid-walk twice).

Fix under test: game/mvp/reports_scan_cache_v1 — a signature-keyed
(file_count, newest_name) slim projection of reports/; both callers filter
in memory. This test pins the IO contract, not wall time (no flaky timing):

  1. warm status call with an unchanged reports/ dir does ZERO reads there;
  2. a new report is picked up (correctness — the cache must not lie);
  3. only the NEW file is read after the change (incremental, not rescan).
"""

from __future__ import annotations

import json
from pathlib import Path


def _mk_world_with_reports(tmp_path, n_reports: int):
    from game.mvp.tick_runner import init_workdir, run_tick

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    contract = str(Path("game") / "contracts" / "game_contract_v0.json")
    run_tick(str(wd), contract)
    rd = wd / "reports"
    rd.mkdir(exist_ok=True)
    for i in range(n_reports):
        (rd / f"scout_synth_{i:05d}.json").write_text(
            json.dumps({"schema": "scout_report_v0", "player_id": "guest_perf",
                        "payload": {"player_id": "guest_perf"}, "tick": i}),
            encoding="utf-8",
        )
    return wd


def test_status_reports_io_is_bounded_on_aged_world_v1(tmp_path, monkeypatch):
    from game.mvp.status_cli import read_status_summary
    from game.mvp.reports_scan_cache_v1 import clear_cache

    wd = _mk_world_with_reports(tmp_path, 600)
    clear_cache()

    # Cold call may read everything once.
    read_status_summary(str(wd), player_id="guest_perf")

    # Count file reads under reports/ during a WARM call.
    reads: list[str] = []
    orig_read_text = Path.read_text

    def counting_read_text(self, *a, **k):
        if "reports" in str(self.parent.name):
            reads.append(self.name)
        return orig_read_text(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", counting_read_text)
    read_status_summary(str(wd), player_id="guest_perf")
    # The "recent reports (last 5)" block legitimately reads up to 5 FULL
    # report docs per call (they carry fields the slim cache does not; a
    # CONSTANT, not O(world age)). Anything beyond that constant means an
    # O(n) directory rescan crept back in.
    assert len(reads) <= 8, (
        f"CONTRACT std.6 FAIL: a warm /status call re-read {len(reads)} "
        f"report files although reports/ did not change — on an aged world "
        f"this is the ~5 000-opens-per-poll collapse (S1). Sample: "
        f"{reads[:8]!r}"
    )

    # Correctness: a NEW report must be picked up (the cache must not lie)…
    (wd / "reports" / "scout_synth_99999.json").write_text(
        json.dumps({"schema": "scout_report_v0", "player_id": "guest_perf",
                    "payload": {"player_id": "guest_perf"}, "tick": 999}),
        encoding="utf-8",
    )
    reads.clear()
    from game.mvp.reports_scan_cache_v1 import count_reports_by_schema
    n = count_reports_by_schema(str(wd), schema="scout_report_v0",
                                player_id="guest_perf", limit=5000)
    assert n == 601, f"cache lied after a new report landed (n={n})"
    # …and only the new file hit the disk (incremental, not a rescan).
    assert len(reads) <= 3, (
        f"CONTRACT std.6 FAIL: one new report triggered {len(reads)} file "
        f"reads — the scan is not incremental."
    )
