"""Tests for keys_audit_v1 module."""

from pathlib import Path

import pytest

from game.mvp.keys_audit_v1 import append_key_audit_event, tail_key_audit


def test_keys_audit_v1_deterministic_output(tmp_path: Path) -> None:
    """Verify that identical inputs produce identical canonical output."""
    workdir = str(tmp_path / "game_work")
    ops_dir = tmp_path / "game_work" / "ops"
    ops_dir.mkdir(parents=True, exist_ok=True)
    
    # Write first event
    res1 = append_key_audit_event(
        workdir=workdir,
        tick=100,
        kind="mint",
        player_id="player_1",
        item_id="key/dungeon_t2",
        qty=1,
        meta={"source": "expedition", "expedition_id": "exp_123"},
    )
    
    # Write second event with same inputs
    res2 = append_key_audit_event(
        workdir=workdir,
        tick=100,
        kind="mint",
        player_id="player_1",
        item_id="key/dungeon_t2",
        qty=1,
        meta={"source": "expedition", "expedition_id": "exp_123"},
    )
    
    # Both should succeed
    assert res1["ok"] is True
    assert res2["ok"] is True
    
    # Read audit file
    audit_path = ops_dir / "keys_audit.jsonl"
    assert audit_path.exists()
    
    lines = audit_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    
    # Parse as JSON
    import json
    ev1 = json.loads(lines[0])
    ev2 = json.loads(lines[1])
    
    # Both should have same schema and structure
    assert ev1["schema"] == "key_audit_v1"
    assert ev2["schema"] == "key_audit_v1"
    assert ev1["kind"] == "mint"
    assert ev2["kind"] == "mint"
    assert ev1["item_id"] == "key/dungeon_t2"
    assert ev2["item_id"] == "key/dungeon_t2"
    assert ev1["tier"] == "t2"
    assert ev2["tier"] == "t2"
    
    # Verify canonical output: same inputs should produce identical JSON strings
    # (This is a property of canonical_dumps)
    from aurion_core.canonical_json import canonical_dumps
    assert canonical_dumps(ev1) == canonical_dumps(ev2)


def test_keys_audit_v1_tail_reads_correct_count(tmp_path: Path) -> None:
    """Verify tail_key_audit returns correct number of items."""
    workdir = str(tmp_path / "game_work")
    ops_dir = tmp_path / "game_work" / "ops"
    ops_dir.mkdir(parents=True, exist_ok=True)
    
    # Write 5 events
    for i in range(5):
        append_key_audit_event(
            workdir=workdir,
            tick=100 + i,
            kind="mint",
            player_id=f"player_{i}",
            item_id="key/dungeon_t2",
            qty=1,
            meta={"index": i},
        )
    
    # Read tail with limit 3
    res = tail_key_audit(workdir, limit=3)
    
    assert res["ok"] is True
    assert len(res["items"]) == 3
    
    # Items should be the newest 3 (most recent events)
    assert res["items"][0]["tick"] == 102
    assert res["items"][1]["tick"] == 103
    assert res["items"][2]["tick"] == 104


def test_keys_audit_v1_supports_all_kinds(tmp_path: Path) -> None:
    """Verify all event kinds (mint, spend, trade) work."""
    workdir = str(tmp_path / "game_work")
    ops_dir = tmp_path / "game_work" / "ops"
    ops_dir.mkdir(parents=True, exist_ok=True)
    
    # Write one of each kind
    append_key_audit_event(workdir=workdir, tick=100, kind="mint", player_id="p1", item_id="key/dungeon_t2", qty=1)
    append_key_audit_event(workdir=workdir, tick=101, kind="spend", player_id="p1", item_id="key/dungeon_t2", qty=1)
    append_key_audit_event(workdir=workdir, tick=102, kind="trade", player_id="p2", item_id="key/dungeon_t3", qty=1)
    
    # Read all
    res = tail_key_audit(workdir, limit=10)
    
    assert res["ok"] is True
    assert len(res["items"]) == 3
    assert res["items"][0]["kind"] == "mint"
    assert res["items"][1]["kind"] == "spend"
    assert res["items"][2]["kind"] == "trade"


def test_keys_audit_v1_fallback_to_root(tmp_path: Path) -> None:
    """Verify audit path falls back to workdir root if ops/ doesn't exist."""
    workdir = str(tmp_path / "game_work")
    # Don't create ops/ directory
    
    # Write event
    res = append_key_audit_event(
        workdir=workdir,
        tick=100,
        kind="mint",
        player_id="player_1",
        item_id="key/dungeon_t2",
        qty=1,
    )
    
    assert res["ok"] is True
    
    # Should write to workdir/keys_audit.jsonl
    audit_path = tmp_path / "game_work" / "keys_audit.jsonl"
    assert audit_path.exists()
    
    # Read should find it
    res2 = tail_key_audit(workdir, limit=10)
    assert res2["ok"] is True
    assert len(res2["items"]) == 1
