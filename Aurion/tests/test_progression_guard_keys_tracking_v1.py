"""Test that progression_guard_v1 correctly counts keys_minted and keys_spent
from ops/keys_audit.jsonl instead of returning hard-coded zeros.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from game.mvp.progression_guard_v1 import _count_key_audit_events_in_window


def _write_audit(workdir: Path, events: list[dict]) -> None:
    ops = workdir / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    audit = ops / "keys_audit.jsonl"
    with audit.open("w", encoding="utf-8") as f:
        for ev in events:
            f.write(canonical_dumps(ev) + "\n")


def test_count_key_audit_mint_in_window() -> None:
    """Correctly sums qty for 'mint' events inside the tick window."""
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d)
        _write_audit(wd, [
            {"schema": "key_audit_v1", "tick": 10, "kind": "mint", "player_id": "p1", "item_id": "key/dungeon_t1", "qty": 2},
            {"schema": "key_audit_v1", "tick": 20, "kind": "mint", "player_id": "p1", "item_id": "key/dungeon_t1", "qty": 1},
            # outside window
            {"schema": "key_audit_v1", "tick": 50, "kind": "mint", "player_id": "p1", "item_id": "key/dungeon_t1", "qty": 5},
            # different player
            {"schema": "key_audit_v1", "tick": 15, "kind": "mint", "player_id": "p2", "item_id": "key/dungeon_t1", "qty": 3},
            # different kind
            {"schema": "key_audit_v1", "tick": 12, "kind": "spend", "player_id": "p1", "item_id": "key/dungeon_t1", "qty": 1},
        ])
        result = _count_key_audit_events_in_window(
            str(wd), player_id="p1", window_start=0, window_end=30, kind="mint"
        )
        assert result == 3, f"Expected 3 (2+1), got {result}"


def test_count_key_audit_spend_in_window() -> None:
    """Correctly sums qty for 'spend' events inside the tick window."""
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d)
        _write_audit(wd, [
            {"schema": "key_audit_v1", "tick": 5,  "kind": "spend", "player_id": "p1", "item_id": "key/dungeon_t2", "qty": 1},
            {"schema": "key_audit_v1", "tick": 15, "kind": "spend", "player_id": "p1", "item_id": "key/dungeon_t2", "qty": 2},
            # outside window
            {"schema": "key_audit_v1", "tick": 40, "kind": "spend", "player_id": "p1", "item_id": "key/dungeon_t2", "qty": 9},
        ])
        result = _count_key_audit_events_in_window(
            str(wd), player_id="p1", window_start=0, window_end=20, kind="spend"
        )
        assert result == 3, f"Expected 3 (1+2), got {result}"


def test_count_key_audit_missing_file_returns_zero() -> None:
    """Returns 0 when no audit file exists (no crash)."""
    with tempfile.TemporaryDirectory() as d:
        result = _count_key_audit_events_in_window(
            d, player_id="p1", window_start=0, window_end=100, kind="mint"
        )
        assert result == 0


def test_count_key_audit_malformed_lines_skipped() -> None:
    """Malformed JSON lines are skipped gracefully."""
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d)
        ops = wd / "ops"
        ops.mkdir()
        (ops / "keys_audit.jsonl").write_text(
            'not-json\n'
            + canonical_dumps({"schema": "key_audit_v1", "tick": 5, "kind": "mint", "player_id": "p1", "item_id": "key/dungeon_t1", "qty": 7})
            + "\n",
            encoding="utf-8",
        )
        result = _count_key_audit_events_in_window(
            str(wd), player_id="p1", window_start=0, window_end=10, kind="mint"
        )
        assert result == 7


def test_count_key_audit_window_boundary_exclusive() -> None:
    """window_end is exclusive: tick == window_end is NOT counted."""
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d)
        _write_audit(wd, [
            {"schema": "key_audit_v1", "tick": 9,  "kind": "mint", "player_id": "p1", "item_id": "key/dungeon_t1", "qty": 1},
            {"schema": "key_audit_v1", "tick": 10, "kind": "mint", "player_id": "p1", "item_id": "key/dungeon_t1", "qty": 1},
        ])
        # window [0, 10) → tick 10 should NOT be counted
        result = _count_key_audit_events_in_window(
            str(wd), player_id="p1", window_start=0, window_end=10, kind="mint"
        )
        assert result == 1, f"Expected 1 (only tick 9), got {result}"


def test_count_key_audit_legacy_root_path() -> None:
    """Falls back to workdir root keys_audit.jsonl if ops/ doesn't exist."""
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d)
        # Write to root (no ops/ dir)
        (wd / "keys_audit.jsonl").write_text(
            canonical_dumps({"schema": "key_audit_v1", "tick": 3, "kind": "mint", "player_id": "p1", "item_id": "key/dungeon_t1", "qty": 4})
            + "\n",
            encoding="utf-8",
        )
        result = _count_key_audit_events_in_window(
            str(wd), player_id="p1", window_start=0, window_end=10, kind="mint"
        )
        assert result == 4
