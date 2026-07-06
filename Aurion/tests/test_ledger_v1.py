from __future__ import annotations

import json
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from game.mvp.ledger import append_entry, project_balance


def test_ledger_entry_schema_and_canonical(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir()
    entry = {
        "tx_id": "tx_1",
        "tick": 5,
        "reason": "test",
        "amount": {"wood": 10},
        "from": "alice",
        "to": "sink",
        "category": "fee",
        "proof_hash": None,
    }
    r = append_entry(str(wd), entry)
    assert r["ok"] is True
    p = wd / "ledger.jsonl"
    line = p.read_text(encoding="utf-8").splitlines()[0]
    obj = json.loads(line)
    assert line == canonical_dumps(obj)
    for k in ("tx_id", "tick", "reason", "amount", "from", "to", "category"):
        assert k in obj


def test_ledger_dedupe_tx_id(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir()
    entry = {"tx_id": "tx_1", "tick": 1, "reason": "dup", "amount": {"wood": 1}, "from": "a", "to": "b", "category": "x", "proof_hash": None}
    r1 = append_entry(str(wd), entry)
    r2 = append_entry(str(wd), entry)
    assert r1["ok"] is True and not r1.get("deduped")
    assert r2["ok"] is True and r2.get("deduped")


def test_ledger_conservation_invariants(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir()
    append_entry(str(wd), {"tx_id": "t1", "tick": 1, "reason": "mint", "amount": {"wood": 5}, "from": "mint", "to": "alice", "category": "mint", "proof_hash": None})
    append_entry(str(wd), {"tx_id": "t2", "tick": 2, "reason": "burn", "amount": {"wood": 5}, "from": "alice", "to": "sink", "category": "sink", "proof_hash": None})
    bal = project_balance(str(wd), "alice")
    assert int(bal.get("wood") or 0) == 0


def test_wallet_balance_projection_matches_ledger(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir()
    append_entry(str(wd), {"tx_id": "t1", "tick": 1, "reason": "mint", "amount": {"wood": 3}, "from": "mint", "to": "alice", "category": "mint", "proof_hash": None})
    append_entry(str(wd), {"tx_id": "t2", "tick": 2, "reason": "fee", "amount": {"wood": 1}, "from": "alice", "to": "sink", "category": "fee", "proof_hash": None})
    bal = project_balance(str(wd), "alice")
    assert int(bal.get("wood") or 0) == 2
