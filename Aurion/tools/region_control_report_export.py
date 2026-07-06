from __future__ import annotations

"""tools.region_control_report_export

Deterministic Region Control report exporter.

Writes:
  reports/region_control_v1.json

This is an ops-style projection over TRUTH files (villages.json, alliances.json).
It has no side-effects outside reports/ and reads no wall-clock time.
"""

from pathlib import Path
from typing import Any, Dict


class RegionControlReportExportError(Exception):
    pass


def export_region_control_report(*, work_root: Path, region_size: int = 10) -> Dict[str, Any]:
    if not isinstance(work_root, Path):
        raise RegionControlReportExportError("work_root_invalid")
    rs = int(region_size or 0)
    if rs <= 0:
        rs = 10

    try:
        from game.mvp.region_control_v1 import write_region_control_report
    except ImportError as e:
        raise RegionControlReportExportError(f"import_failed:{e}") from e

    out = write_region_control_report(str(work_root), region_size=int(rs))
    # normalize returned shape
    rep = out.get("report") if isinstance(out, dict) else None
    if not isinstance(rep, dict):
        rep = {}
    return {"ok": True, "schema": "region_control_report_export_v1", "region_size": int(rs), "report": rep}
