from __future__ import annotations

import argparse
from pathlib import Path
from typing import Final

from aurion_core.canonical_json import canonical_dumps
from tools.game_balance_contract import run_balance_contract

SCHEMA: Final[str] = "balance_contract_v1"


def export_balance_contract_proof(*, repo_root: Path, work_root: Path, battles: int = 100) -> Path:
    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_path = reports_dir / "balance_contract.json"

    doc = run_balance_contract(repo_root=repo_root, battles=int(battles))
    out_path.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return out_path


def main() -> int:
    ap = argparse.ArgumentParser(prog="aurion.balance_contract_proof")
    ap.add_argument("--repo-root", default=None)
    ap.add_argument("--work-root", required=True)
    ap.add_argument("--battles", type=int, default=100)
    args = ap.parse_args()

    repo_root = Path(args.repo_root) if args.repo_root else Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root)
    export_balance_contract_proof(repo_root=repo_root, work_root=work_root, battles=int(args.battles))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
