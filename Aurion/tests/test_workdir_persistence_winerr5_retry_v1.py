"""Truth-file atomic writes must survive the Windows reader/writer race.

Found live (2026-07-12, real launcher stack): a status reader holding
world.json open while the ticker's save_state ran made os.replace fail
with PermissionError WinError 5 — the tick crashed, the world paused and
the player saw "the world engine hit an error and paused" mid-onboarding
(ops/ticker_errors.log carries the exact tracebacks for world.json and
players.json).

write_json_atomic already had a bounded PermissionError retry — but ONLY
for non-truth files; truth files (world/players/villages.json) took a
single unretried os.replace, so precisely the most important writes were
the fragile ones. Truth files now share the same bounded retry and stay
fail-loud: on exhaustion the original PermissionError propagates.

Non-truth semantics are deliberately unchanged: exhaustion surfaces as
AssertionError carrying the caller-supplied code (the recorded contract in
test_workdir_persistence_parity_v1; tick_runner passes its own code).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from game.persistence import workdir_persistence_v1 as wp

pytestmark = [pytest.mark.product]


def _valid_world_doc(tmp_path: Path) -> dict:
    from game.mvp.tick_runner import init_workdir

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1)
    return json.loads((wd / "world.json").read_text(encoding="utf-8")), wd


class _FlakyReplace:
    """os.replace stand-in that denies the first N calls, then delegates."""

    def __init__(self, deny_first: int):
        self.deny_first = int(deny_first)
        self.calls = 0
        self.real = os.replace

    def __call__(self, src, dst):
        self.calls += 1
        if self.calls <= self.deny_first:
            raise PermissionError(5, "Access is denied (simulated WinError 5)")
        return self.real(src, dst)


def test_truth_file_write_survives_transient_permission_error(tmp_path, monkeypatch):
    world, wd = _valid_world_doc(tmp_path)
    world["tick"] = int(world.get("tick", 0)) + 1
    flaky = _FlakyReplace(deny_first=3)
    monkeypatch.setattr(wp.os, "replace", flaky)
    wp.write_json_atomic(wd / "world.json", world)
    assert flaky.calls == 4, "expected 3 denied attempts + 1 success"
    on_disk = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    assert int(on_disk["tick"]) == int(world["tick"])


def test_truth_file_write_stays_loud_on_persistent_denial(tmp_path, monkeypatch):
    world, wd = _valid_world_doc(tmp_path)
    flaky = _FlakyReplace(deny_first=10_000)
    monkeypatch.setattr(wp.os, "replace", flaky)
    with pytest.raises(PermissionError):
        wp.write_json_atomic(wd / "world.json", world)
    assert flaky.calls > 1, (
        "a single unretried attempt is exactly the fragility that paused "
        "the live world — truth files must retry before failing loud"
    )


def test_non_truth_default_keeps_assertion_error_contract(tmp_path, monkeypatch):
    doc = {"schema": "test_doc_v1", "value": 1}
    target = tmp_path / "not_a_truth_file.json"
    flaky = _FlakyReplace(deny_first=10_000)
    monkeypatch.setattr(wp.os, "replace", flaky)
    with pytest.raises(AssertionError):
        wp.write_json_atomic(target, doc)
