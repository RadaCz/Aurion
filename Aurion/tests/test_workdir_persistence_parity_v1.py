"""D1.3.1: tick_runner._write_json vs shared write_json_atomic observable contracts."""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from aurion_core.canonical_json import canonical_dumps
from game.mvp.tick_runner import _write_json, init_workdir
from game.persistence.workdir_persistence_v1 import write_json_atomic


def _valid_world(tmp_path: Path) -> dict:
    seed_dir = tmp_path / "seed"
    init_workdir(str(seed_dir), seed=1, season_length_ticks=30)
    return json.loads((seed_dir / "world.json").read_text(encoding="utf-8"))


def _valid_hero_market() -> dict:
    return {"schema": "hero_market_v1", "schema_version": 1, "seq": 0, "offers": []}


def test_truth_valid_write(tmp_path: Path) -> None:
    world = _valid_world(tmp_path)
    target = tmp_path / "out" / "world.json"
    _write_json(target, world)
    assert target.is_file()
    assert b"\r\n" not in target.read_bytes()


def test_truth_invalid_schema_raises_unwrapped(tmp_path: Path) -> None:
    target = tmp_path / "world.json"
    with pytest.raises(Exception) as exc:
        _write_json(target, {})
    assert "LAST_ACTIVE_TICK_UPDATE_FAILED" not in str(exc.value)


def test_non_truth_schema_failure_tick_runner_code(tmp_path: Path) -> None:
    target = tmp_path / "hero_market.json"
    with pytest.raises(AssertionError) as exc:
        _write_json(target, {})
    assert str(exc.value) == "LAST_ACTIVE_TICK_UPDATE_FAILED"


def test_non_truth_schema_failure_workdir_code(tmp_path: Path) -> None:
    target = tmp_path / "hero_market.json"
    with pytest.raises(AssertionError) as exc:
        write_json_atomic(target, {})
    assert str(exc.value) == "WORKDIR_JSON_WRITE_SCHEMA_FAILED"


def test_canonical_lf_bytes(tmp_path: Path) -> None:
    target = tmp_path / "hero_market.json"
    _write_json(target, _valid_hero_market())
    raw = target.read_bytes()
    assert raw.endswith(b"\n")
    assert b"\r" not in raw


def test_fallback_serialization_when_canonical_raises(tmp_path: Path) -> None:
    target = tmp_path / "hero_market.json"
    payload = _valid_hero_market()
    payload = dict(payload)
    payload["seq"] = 1
    with patch("game.persistence.workdir_persistence_v1.canonical_dumps", side_effect=ValueError("boom")):
        _write_json(target, payload)
    assert json.loads(target.read_text(encoding="utf-8"))["seq"] == 1


def test_truth_replace_failure_propagates(tmp_path: Path) -> None:
    world = _valid_world(tmp_path)
    target = tmp_path / "world.json"
    with patch("os.replace", side_effect=OSError("truth_replace_failed")):
        with pytest.raises(OSError, match="truth_replace_failed"):
            _write_json(target, world)
    assert target.with_suffix(".json.tmp").is_file()
    assert not target.is_file()


def test_non_truth_permission_once_then_success(tmp_path: Path) -> None:
    target = tmp_path / "hero_market.json"
    payload = _valid_hero_market()
    calls = {"n": 0}
    real_replace = os.replace

    def _flaky(src, dst):
        calls["n"] += 1
        if calls["n"] == 1:
            raise PermissionError("locked")
        return real_replace(src, dst)

    with patch("os.replace", _flaky):
        _write_json(target, payload)
    assert target.is_file()
    assert not target.with_suffix(".json.tmp").exists()


def test_non_truth_permission_30x_tick_runner_code(tmp_path: Path) -> None:
    target = tmp_path / "hero_market.json"
    payload = _valid_hero_market()
    with patch("os.replace", side_effect=PermissionError("denied")):
        with pytest.raises(AssertionError) as exc:
            _write_json(target, payload)
    assert str(exc.value) == "TICK_RUNNER_FILE_WRITE_PERMISSION_FAILED"
    assert isinstance(exc.value.__cause__, PermissionError)


def test_non_truth_permission_30x_workdir_code(tmp_path: Path) -> None:
    target = tmp_path / "hero_market.json"
    payload = _valid_hero_market()
    with patch("os.replace", side_effect=PermissionError("denied")):
        with pytest.raises(AssertionError) as exc:
            write_json_atomic(target, payload)
    assert str(exc.value) == "WORKDIR_JSON_WRITE_PERMISSION_FAILED"


def test_tmp_persists_after_non_truth_replace_exhaustion(tmp_path: Path) -> None:
    target = tmp_path / "hero_market.json"
    payload = _valid_hero_market()
    with patch("os.replace", side_effect=PermissionError("denied")):
        with pytest.raises(AssertionError):
            _write_json(target, payload)
    tmp = target.with_suffix(".json.tmp")
    assert tmp.is_file()
    assert not target.is_file()
    assert canonical_dumps(payload) in tmp.read_text(encoding="utf-8")
