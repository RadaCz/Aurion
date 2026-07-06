"""Aurion 603 — Game API playtest 60s contract test.

Validates that the full playtest sequence runs end-to-end on a local
ephemeral server:
  api_health → game_health → new_player → tick_register →
  profile → map_scan → tile_explain →
  travel_start → tick_travel → profile_arrived →
  dungeon_enter → tick_dungeon →
  export

Gate: no step has step_status == "fail".
Allowed: "ok", "blocked_missing_public_contract", "skipped_dependency_blocked".
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.game_api_playtest_60s_contract_v1 import run_local_server_playtest

pytestmark = [pytest.mark.t1]

_EXPECTED_STEP_NAMES = [
    "api_health",
    "game_health",
    "new_player",
    "tick_register",
    "profile",
    "map_scan",
    "tile_explain",
    "travel_start",
    "tick_travel",
    "profile_arrived",
    "dungeon_enter",
    "tick_dungeon",
    "export",
]

_ALLOWED_STATUSES = {"ok", "blocked_missing_public_contract", "skipped_dependency_blocked"}


def test_playtest_60s_contract_v1(tmp_path: Path) -> None:
    """Full local-mode playtest: no step must fail."""
    wd = tmp_path / "playtest_wd"
    wd.mkdir()
    report_path = tmp_path / "playtest_report.json"

    doc = run_local_server_playtest(workdir=wd, report_path=report_path)

    # Report was written and is valid JSON.
    assert report_path.exists(), "report file must be written"
    loaded = json.loads(report_path.read_text(encoding="utf-8"))
    assert loaded.get("schema") == "game_api_playtest_60s_contract_v1"

    # All expected step names present.
    steps = doc.get("steps") or []
    step_names = [s.get("name") for s in steps if isinstance(s, dict)]
    for expected in _EXPECTED_STEP_NAMES:
        assert expected in step_names, f"Missing step: {expected!r} in {step_names}"

    # No step has status "fail".
    failed = [
        s for s in steps
        if isinstance(s, dict) and s.get("step_status") == "fail"
    ]
    assert not failed, (
        "Playtest steps must not fail:\n"
        + "\n".join(
            f"  {s['name']}: {s.get('detail', '')}" for s in failed
        )
    )

    # All statuses are known/allowed.
    unknown = [
        s for s in steps
        if isinstance(s, dict) and s.get("step_status") not in _ALLOWED_STATUSES
    ]
    assert not unknown, f"Unknown step_status values: {unknown}"

    # doc["ok"] reflects zero failures.
    assert doc.get("ok") is True, f"doc['ok'] must be True; failed_steps={doc.get('failed_steps')}"

    # Critical proofs: player_id exists, dungeon coords found.
    assert doc.get("player_id"), "player_id must be set"
    assert doc.get("dungeon") is not None, "dungeon POI must be found (seed=1, r=4)"
