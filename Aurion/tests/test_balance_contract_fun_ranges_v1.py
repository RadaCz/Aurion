from __future__ import annotations

import json
from pathlib import Path

from tools.game_balance_contract_proof import export_balance_contract_proof


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_balance_contract_has_sane_ranges_v1(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "w"
    work_root.mkdir()

    out = export_balance_contract_proof(repo_root=repo_root, work_root=work_root, battles=60)
    doc = _load_json(out)
    assert doc.get("schema") == "balance_contract_v1"
    assert bool(doc.get("ok")) is True

    # determinism within this process: serialized output stable on rerun
    out2 = export_balance_contract_proof(repo_root=repo_root, work_root=work_root, battles=60)
    doc2 = _load_json(out2)
    assert doc == doc2
