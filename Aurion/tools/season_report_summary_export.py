"""tools.season_report_summary_export

Season report summary (V1).

Purpose
-------
Produce a small deterministic summary artifact derived from:
  - work_root/out/season_resolution.json (if present)

This tool is intentionally read-only over inputs and produces:
  - work_root/reports/season_report_summary.json

No time, no random, no network.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def export_season_report_summary(*, work_root: Path) -> None:
    """Export season report summary.

    Contract
    --------
    Inputs:
      work_root: Path (1..1) existing directory

    Outputs:
      Writes reports/season_report_summary.json (deterministic).
      If season resolution is missing, writes ok:false with reason.
    """

    out_path = work_root / "reports" / "season_report_summary.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    res_path = work_root / "out" / "season_resolution.json"
    res = _read_json(res_path)
    if not isinstance(res, dict):
        payload: Dict[str, Any] = {
            "schema": "season_report_summary_v1",
            "ok": False,
            "reason": "missing_or_invalid_season_resolution",
        }
        out_path.write_text(canonical_dumps(payload), encoding="utf-8")
        return

    # Minimal stable subset.
    payload = {
        "schema": "season_report_summary_v1",
        "ok": True,
        "season_id": str(res.get("season_id") or ""),
        "end_tick": int(res.get("end_tick") or 0),
        "end_reason": str(res.get("end_reason") or ""),
        "winner": res.get("winner"),
        "dominance": res.get("dominance"),
    }
    out_path.write_text(canonical_dumps(payload), encoding="utf-8")


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Export season report summary")
    p.add_argument("--work-root", required=True)
    args = p.parse_args()

    work_root = Path(str(args.work_root))
    export_season_report_summary(work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
