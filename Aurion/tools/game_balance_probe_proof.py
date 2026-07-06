"""Game balance probe proof (ship-safe).

Contract:
  - Deterministically simulates a fixed number of battles.
  - Applies guardrails against degenerate balance (winrate 0.0/1.0, loot cap, casualty sanity).
  - Exports a report consumed by ship-mode scoreboard.

Fail-closed: any exception yields ok=false with reason.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final

import json

from aurion_core.canonical_json import canonical_dumps

from tools.game_balance_probe import run_balance_probe


SCHEMA: Final[str] = "game_balance_probe_v1"


def export_game_balance_probe_proof(*, repo_root: Path, work_root: Path, battles: int = 100) -> Path:
    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_path = reports_dir / "game_balance_probe.json"

    doc: dict[str, Any]
    try:
        probe = run_balance_probe(repo_root=repo_root, battles=int(battles))
        # Guardrails (must match tests/ship expectations).
        wr = probe.get("winrate_attacker")
        loot_cap_exceeded = probe.get("loot_cap_exceeded")
        avg_ratio = probe.get("avg_casualty_ratio")
        max_ratio = probe.get("max_casualty_ratio")
        ok = bool(
            isinstance(wr, float)
            and 0.0 < float(wr) < 1.0
            and float(wr) > 0.05
            and float(wr) < 0.95
            and loot_cap_exceeded is False
            and isinstance(avg_ratio, float)
            and isinstance(max_ratio, float)
            and float(avg_ratio) >= 0.05
            and float(avg_ratio) <= 0.95
            and float(max_ratio) <= 1.0
        )
        doc = {
            "schema": SCHEMA,
            "ok": bool(ok),
            "battles": int(battles),
            "probe": probe,
        }
    except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
        doc = {"schema": SCHEMA, "ok": False, "battles": int(battles), "probe": None, "reason": "collector_failed"}

    out_path.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return out_path


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="aurion.game_balance_probe_proof")
    ap.add_argument("--workdir", default="workdir", help="Work root")
    ap.add_argument("--battles", type=int, default=100)
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.workdir).resolve()
    export_game_balance_probe_proof(repo_root=repo_root, work_root=work_root, battles=int(args.battles))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
