"""Aurion Report Journal v1 (Patch 722).

Assembles a readable, chronological journal of what happened in a game workdir
from the report files the engine already writes (last action report,
per-tick production-applied records, battle replays). No engine/endpoint change
— it reads workdir/reports/ and produces a single ordered journal.

Output entry shape:
  {tick, kind, summary, source}
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_TICK_RE = re.compile(r"tick_(\d+)")


def _entry(tick: int, kind: str, summary: str, source: str) -> dict[str, Any]:
    return {"tick": tick, "kind": kind, "summary": summary, "source": source}


def build_journal(*, workdir: Path, limit: int = 20) -> dict[str, Any]:
    reports = workdir / "reports"
    entries: list[dict[str, Any]] = []

    if reports.exists():
        for f in sorted(reports.glob("*.json")):
            name = f.name
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict):
                continue

            if name.startswith("last_action_"):
                entries.append(_entry(
                    int(data.get("tick") or 0), "action",
                    str(data.get("summary") or "(action)"), name))
            elif name.startswith("production_applied"):
                m = _TICK_RE.search(name)
                tick = int(m.group(1)) if m else int(data.get("tick") or 0)
                entries.append(_entry(tick, "production",
                                      "resources produced this tick", name))
            elif "battle" in name or "replay" in name:
                entries.append(_entry(int(data.get("tick") or 0), "battle",
                                      "battle/replay recorded", name))

    entries.sort(key=lambda e: (e["tick"], e["source"]))
    journal = entries[-limit:]

    return {
        "schema": "report_journal_v1",
        "ok": True,
        "total_events": len(entries),
        "shown": len(journal),
        "kinds": sorted({e["kind"] for e in journal}),
        "journal": journal,
    }


def run_journal(*, workdir: Path, report_path: Path, limit: int = 20) -> dict[str, Any]:
    doc = build_journal(workdir=workdir, limit=limit)
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    print(f"  [journal] {doc['total_events']} events, showing {doc['shown']}, kinds={doc['kinds']}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--workdir", required=True)
    p.add_argument("--report", default=str(ROOT / "reports" / "report_journal_722.json"))
    a = p.parse_args()
    doc = run_journal(
        workdir=Path(a.workdir).resolve(),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    print(f"[722] events={doc['total_events']} shown={doc['shown']}")
    sys.exit(0)
