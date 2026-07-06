from __future__ import annotations

import json
from pathlib import Path

from aurion.tools.gold_freeze_snapshot import write_gold_bundle
from aurion.tools.factory_autopilot_cli import _canonical_json_bytes, _sha256_hex


def test_gold_freeze_bundle_and_chain_are_deterministic(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    work_root = tmp_path / "work"
    repo_root.mkdir()
    work_root.mkdir()

    # Create a touched file.
    p = repo_root / "aurion_core" / "x.txt"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("hello", encoding="utf-8")

    contract = {"goal": "X", "scope": ["aurion_core/"], "forbidden": []}
    contract_hash = _sha256_hex(_canonical_json_bytes(contract))
    wi_hash = _sha256_hex(_canonical_json_bytes({"a": 1}))

    r1 = write_gold_bundle(
        work_root=work_root,
        seq=1,
        contract_id="c1",
        repo_root=repo_root,
        touched_files=("aurion_core/x.txt",),
        contract=contract,
        contract_hash=contract_hash,
        work_item_hash=wi_hash,
    )
    assert r1.prev_hash is None
    assert r1.bundle_hash

    # Second snapshot forms a chain.
    p.write_text("hello2", encoding="utf-8")
    r2 = write_gold_bundle(
        work_root=work_root,
        seq=2,
        contract_id="c2",
        repo_root=repo_root,
        touched_files=("aurion_core/x.txt",),
        contract=contract,
        contract_hash=contract_hash,
        work_item_hash=wi_hash,
    )
    assert r2.prev_hash == r1.bundle_hash

    # Chain file must have two lines.
    chain = (work_root / ".aurion" / "gold_chain.jsonl").read_text(encoding="utf-8").splitlines()
    assert len([x for x in chain if x.strip()]) == 2
    last = json.loads(chain[-1])
    assert last["prev_hash"] == r1.bundle_hash
    assert last["bundle_hash"] == r2.bundle_hash
