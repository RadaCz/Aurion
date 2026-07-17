"""CONTRACT std. perf — per-tick cost stays flat as the world ages (CONTRACT-19).

Backbone blocker (art. 1/2): on a persisted world a new player hangs forever
at "Zakladam vesnici". Root cause profiled live: every tick runs the economy
guardian, whose report-consumption check globbed and json-parsed EVERY file in
reports/. reports/ grows ~12 production_applied_* files per tick unboundedly
(25,809 files at tick ~2000), so the per-tick cost — and beta/start, which runs
a tick synchronously — scaled with world age (0.15 s -> >70 s). A new guest
could never register inside the client's timeout.

The consumption check only ever acts on four report schemas, each written under
a fixed filename prefix (craft_/gear_transform_/spell_/salvage_). Scanning only
those prefixes is byte-identical to scanning every *.json — the excluded files
can never carry those schemas — but keeps the cost flat.

Pins:
- check_workdir reads only prefix-matching reports, NOT the whole reports/ dir,
  so its cost does not scale with the count of unrelated (production_applied_*)
  reports.
- The returned `problems` are identical whether or not a pile of irrelevant
  reports is present (perf refactor, not a behaviour change).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp import economy_invariants


def _seed_min_world(wd: Path) -> None:
    (wd / "world.json").write_text(
        json.dumps({"schema": "world_v0", "tick": 2000, "params": {"resource_cap": 500}}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (wd / "villages.json").write_text(
        json.dumps({"schema": "villages_v0", "villages": {}}, sort_keys=True) + "\n", encoding="utf-8"
    )
    (wd / "players.json").write_text(
        json.dumps({"schema": "players_v0", "players": {}}, sort_keys=True) + "\n", encoding="utf-8"
    )


def _write_report(reports: Path, name: str, doc: dict) -> None:
    (reports / name).write_text(json.dumps(doc, sort_keys=True) + "\n", encoding="utf-8")


def test_check_workdir_does_not_read_whole_reports_dir_v1(tmp_path: Path, monkeypatch) -> None:
    wd = tmp_path
    _seed_min_world(wd)
    reports = wd / "reports"
    reports.mkdir()

    # One report of a schema the consumption check actually inspects...
    _write_report(reports, "salvage_abc.json", {
        "schema": "salvage_report_v0", "shard_type": "iron", "shards": 3,
        "effects": [{"type": "shards_delta", "delta": {"iron": 3}}],
    })
    # ...buried under a pile of high-volume reports that can never match any
    # consumption schema (this is what grows every tick on a live world).
    for i in range(4000):
        _write_report(reports, f"production_applied_v1_tick_{i}.json",
                      {"schema": "production_applied_v1", "tick": i})

    # Count how many report files get opened for reading.
    real_read_text = Path.read_text
    reads: list[str] = []

    def _counting_read_text(self, *a, **k):  # type: ignore[no-untyped-def]
        try:
            if reports in self.parents:
                reads.append(self.name)
        except (OSError, ValueError):
            pass
        return real_read_text(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", _counting_read_text)

    result = economy_invariants.check_workdir(str(wd))

    assert result["ok"] is True, result
    # The 4000 production_applied reports must NOT be read — only the handful of
    # consumption-relevant (prefix-matching) reports.
    assert len(reads) <= 8, (
        f"CONTRACT-19 FAIL: check_workdir read {len(reads)} report files — it is "
        f"scanning the whole reports/ dir every tick, so per-tick cost (and "
        f"beta/start, which runs a tick) scales with world age and new players "
        f"cannot enter. Reads: {reads[:12]}"
    )
    assert any(n.startswith("salvage_") for n in reads), (
        "the relevant consumption report must still be checked"
    )


def test_check_workdir_output_identical_with_irrelevant_reports_v1(tmp_path: Path) -> None:
    """Perf refactor is byte-identical: irrelevant reports never change output."""
    def _run(with_noise: bool) -> dict:
        wd = tmp_path / ("noise" if with_noise else "clean")
        wd.mkdir()
        _seed_min_world(wd)
        reports = wd / "reports"
        reports.mkdir()
        # A consumption report that SHOULD raise a problem (delta mismatch), to
        # prove the check still fires after the glob narrowing.
        _write_report(reports, "craft_x.json", {
            "schema": "craft_report_v0", "shards": {"iron": 5},
            "effects": [{"type": "shards_delta", "delta": {"iron": -3}}],  # need 5, got 3
        })
        if with_noise:
            for i in range(1500):
                _write_report(reports, f"production_applied_v1_tick_{i}.json",
                              {"schema": "production_applied_v1", "tick": i})
        return economy_invariants.check_workdir(str(wd))

    clean = _run(False)
    noisy = _run(True)
    assert clean["problems"] == noisy["problems"], (
        "adding irrelevant reports changed the invariant verdict — the perf "
        "refactor must be behaviour-preserving (byte-identical problems)."
    )
    assert any(p.get("kind") == "craft_shards_delta_mismatch" for p in clean["problems"]), (
        "the craft consumption check must still detect the seeded mismatch"
    )
