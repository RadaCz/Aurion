"""D1.2.2: expedition resolved marker staging lifecycle (failure-safe)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import (
    apply_event,
    abort_expedition_marker_staging,
    init_workdir,
    save_state,
    _EXPEDITION_MARKER_STAGING,
    _flush_staged_expedition_markers,
    _stage_expedition_resolved_marker,
)
import game.mvp.tick_runner as tick_runner

REPO_ROOT = Path(__file__).resolve().parents[1]
PID = "p1"


def _rj(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _record(eid: str) -> dict:
    return {"expedition_id": eid, "owner_id": PID, "hero_id": f"hero_{PID}",
            "expedition_key": "tutorial_keyrun", "status": "RESOLVED", "claimed": False}


def _write_expeditions(wd: Path, records: list) -> None:
    (wd / "expeditions.json").write_text(
        json.dumps({"schema": "expeditions_v1", "items": records}, sort_keys=True) + "\n",
        encoding="utf-8")


def _setup(wd: Path) -> tuple[dict, dict, dict]:
    init_workdir(str(wd), seed=1, season_length_ticks=300)
    (wd / "ux_config.json").write_text(json.dumps({
        "schema": "ux_config_v1",
        "enable": {"onboarding_objectives": True},
    }, sort_keys=True) + "\n", encoding="utf-8")
    return _rj(wd / "world.json"), _rj(wd / "players.json"), _rj(wd / "villages.json")


def _ev(eid: str, ev_id: str, *, tier: int = 1) -> dict:
    return {"schema": "event_v0", "id": ev_id, "execute_tick": 1,
            "type": "EXPEDITION_RESOLVED",
            "payload": {"player_id": PID, "expedition_id": eid, "tier": tier}}


@pytest.fixture(autouse=True)
def _clear_marker_staging() -> None:
    yield
    _EXPEDITION_MARKER_STAGING.clear()


def test_apply_event_without_save_state_is_in_memory_only_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    world, players, villages = _setup(wd)
    _write_expeditions(wd, [_record("exp_mem")])
    apply_event(world, players, villages, _ev("exp_mem", "ev_mem"), wd / "reports")
    assert "exp_mem" in (world.get("expedition_resolved_receipts") or {})
    assert _EXPEDITION_MARKER_STAGING.get(str(wd))
    rec = (_rj(wd / "expeditions.json").get("items") or [{}])[0]
    assert not rec.get("resolved_effects_applied")
    assert "exp_mem" not in (_rj(wd / "world.json").get("expedition_resolved_receipts") or {})
    abort_expedition_marker_staging(str(wd))
    assert str(wd) not in _EXPEDITION_MARKER_STAGING


def test_save_state_world_failure_aborts_staging_v1(tmp_path: Path, monkeypatch) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    world, players, villages = _setup(wd)
    _write_expeditions(wd, [_record("exp_fail")])
    apply_event(world, players, villages, _ev("exp_fail", "ev_fail"), wd / "reports")
    assert _EXPEDITION_MARKER_STAGING.get(str(wd))

    orig = tick_runner._write_json

    def _boom_on_world(path, data):
        if path.name == "world.json":
            raise OSError("simulated world save failure")
        return orig(path, data)

    monkeypatch.setattr(tick_runner, "_write_json", _boom_on_world)
    with pytest.raises(OSError):
        save_state(str(wd), world, players, villages)
    assert str(wd) not in _EXPEDITION_MARKER_STAGING
    assert "exp_fail" not in (_rj(wd / "world.json").get("expedition_resolved_receipts") or {})
    rec = (_rj(wd / "expeditions.json").get("items") or [{}])[0]
    assert not rec.get("resolved_effects_applied")


def test_marker_flush_failure_receipt_blocks_double_count_v1(tmp_path: Path, monkeypatch) -> None:
    """Marker flush fails after world commit: receipt blocks double-count; marker
    repair requires a subsequent encounter (replay) for that expedition_id."""
    wd = tmp_path / "w"
    wd.mkdir()
    world, players, villages = _setup(wd)
    _write_expeditions(wd, [_record("exp_partial")])
    apply_event(world, players, villages, _ev("exp_partial", "ev_partial"), wd / "reports")

    orig_flush = tick_runner._flush_staged_expedition_markers

    def _boom_flush(workdir: str) -> None:
        raise OSError("simulated marker flush failure")

    monkeypatch.setattr(tick_runner, "_flush_staged_expedition_markers", _boom_flush)
    with pytest.raises(OSError):
        save_state(str(wd), world, players, villages)
    assert str(wd) not in _EXPEDITION_MARKER_STAGING
    assert "exp_partial" in (_rj(wd / "world.json").get("expedition_resolved_receipts") or {})
    rec = (_rj(wd / "expeditions.json").get("items") or [{}])[0]
    assert not rec.get("resolved_effects_applied")

    world2 = _rj(wd / "world.json")
    players2 = _rj(wd / "players.json")
    villages2 = _rj(wd / "villages.json")
    apply_event(world2, players2, villages2, _ev("exp_partial", "ev_partial_replay"), wd / "reports")
    pp = ((world2.get("stats") or {}).get("per_player") or {}).get(PID) or {}
    assert int(pp.get("expeditions_resolved") or 0) == 1
    monkeypatch.undo()
    save_state(str(wd), world2, players2, villages2)
    rec2 = (_rj(wd / "expeditions.json").get("items") or [{}])[0]
    assert rec2.get("resolved_effects_applied") is True


def test_flush_merges_patches_onto_fresh_disk_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _setup(wd)
    _write_expeditions(wd, [_record("exp_old")])
    _stage_expedition_resolved_marker(str(wd), "exp_old", event_id="ev_old", tick=1)
    _write_expeditions(wd, [_record("exp_old"), _record("exp_new")])
    _flush_staged_expedition_markers(str(wd))
    items = _rj(wd / "expeditions.json").get("items") or []
    by_id = {it["expedition_id"]: it for it in items}
    assert by_id["exp_old"].get("resolved_effects_applied") is True
    assert by_id["exp_new"].get("resolved_effects_applied") is not True


def test_staging_isolated_per_workdir_v1(tmp_path: Path) -> None:
    wd1 = tmp_path / "w1"
    wd2 = tmp_path / "w2"
    wd1.mkdir()
    wd2.mkdir()
    _setup(wd1)
    _setup(wd2)
    _write_expeditions(wd1, [_record("exp_w1")])
    _write_expeditions(wd2, [_record("exp_w2")])
    _stage_expedition_resolved_marker(str(wd1), "exp_w1", event_id="ev1", tick=1)
    _stage_expedition_resolved_marker(str(wd2), "exp_w2", event_id="ev2", tick=1)
    _flush_staged_expedition_markers(str(wd1))
    assert str(wd1) not in _EXPEDITION_MARKER_STAGING
    assert str(wd2) in _EXPEDITION_MARKER_STAGING
    rec2 = (_rj(wd2 / "expeditions.json").get("items") or [{}])[0]
    assert not rec2.get("resolved_effects_applied")


def test_receipt_registry_size_estimate_v1() -> None:
    from aurion_core.canonical_json import canonical_dumps

    def _size(n: int) -> int:
        world = {"schema": "world_v0", "tick": 1, "expedition_resolved_receipts": {}}
        for i in range(n):
            world["expedition_resolved_receipts"][f"exp_{i:08d}"] = f"ev_{i:08d}"
        return len((canonical_dumps(world) + "\n").encode("utf-8"))

    s10k = _size(10_000)
    s100k = _size(100_000)
    assert s10k > 250_000, f"10k receipts unexpectedly small: {s10k}"
    assert s100k > 2_500_000, f"100k receipts unexpectedly small: {s100k}"
    # ~29 bytes/receipt entry; 100k ~2.9MB. Debt: migrate to immutable receipt ledger.
