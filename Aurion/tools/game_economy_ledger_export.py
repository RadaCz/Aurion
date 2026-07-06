from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, Tuple

from aurion_core.canonical_json import canonical_dumps


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def export_game_economy_ledger(*, repo_root: Path, work_root: Path, seed: int) -> Tuple[Path, Path]:
    """Export a minimal deterministic economy ledger artifact and its report.

    Writes:
      - artifacts/economy_ledger.json (payload)
      - reports/game_economy_ledger.json (report)
    """

    _ = repo_root  # reserved for future read-only inputs
    payload_dir = work_root / "game" / "out" / "artifacts"
    payload_dir.mkdir(parents=True, exist_ok=True)
    payload_path = payload_dir / "economy_ledger.json"

    # Tiny deterministic ledger stub.
    ledger_obj: Dict[str, Any] = {
        "schema": "game_economy_ledger_artifact_v1",
        "schema_version": 1,
        "seed": int(seed),
        "accounts": [
            {"id": "treasury", "balances": {"GOLD": 1_000, "FOOD": 500}},
            {"id": "npc_bank", "balances": {"GOLD": 100, "FOOD": 100}},
        ],
    }
    artifact_bytes = canonical_dumps(ledger_obj).encode("utf-8")

    if not payload_path.exists():
        payload_path.write_bytes(artifact_bytes)
    else:
        existing = payload_path.read_bytes()
        if existing != artifact_bytes:
            raise ValueError("economy_ledger payload differs from canonical output")

    payload_bytes = payload_path.read_bytes()
    payload_sha256 = _sha256_bytes(payload_bytes)

    # Summaries (deterministic) derived from the stub above.
    total_accounts = 2
    total_supply_by_token = {"FOOD": 600, "GOLD": 1_100}

    report_payload: Dict[str, Any] = {
        "schema": "game_economy_ledger_v1",
        "schema_version": 1,
        "ok": True,
        "seed": int(seed),
        "total_accounts": int(total_accounts),
        "total_supply_by_token": dict(total_supply_by_token),
        "payload_path": (Path("artifacts") / "economy_ledger.json").as_posix(),
        "payload_sha256": str(payload_sha256),
        "generated_by": "tools/game_economy_ledger_export.py",
        "inputs_hash": "",
    }

    report_path = work_root / "reports" / "game_economy_ledger.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(canonical_dumps(report_payload), encoding="utf-8")
    return payload_path, report_path


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Export deterministic game economy ledger artifact")
    p.add_argument("--work-root", required=True)
    p.add_argument("--seed", type=int, default=1)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_economy_ledger(repo_root=repo_root, work_root=work_root, seed=int(args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
