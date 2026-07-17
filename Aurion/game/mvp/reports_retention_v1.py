"""Deterministic retention for high-volume per-tick report artifacts.

CONTRACT-19b: the tick writes one ``production_applied_v1_tick_{T}_village_{V}.json``
report per producing village per tick. Nobody needs the full history — the only
gameplay reader (``hud_v1``) reads the *current* tick's report by exact name, and
the deterministic proof hashes only world/players/villages/audit (not reports/).
Left unbounded the directory grows ~12 files/tick forever, which made every
full-directory reports scan (economy guardian, quests, questline, status) and the
NTFS large-directory write cost scale with world age until a new player could no
longer register ("Zakladam vesnici" hung).

Pruning is a pure function of tick numbers parsed from filenames, so it is
deterministic: the same world run twice deletes exactly the same set. The
retention window is kept comfortably above the golden baseline's run length so
baseline generation never prunes and the golden's reports-inclusive combined
hash is unchanged.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

# Keep this strictly greater than the longest deterministic golden/gate run
# (baseline_v4 = 60 ticks) so those runs never trigger a prune and their
# reports-inclusive hashes stay byte-identical.
DEFAULT_KEEP_TICKS = 120

_PRODUCTION_APPLIED_RE = re.compile(r"^production_applied_v1_tick_(\d+)_village_.*\.json$")


def prune_production_applied_reports(
    reports_dir: Path | str | None,
    *,
    current_tick: int,
    keep_ticks: int = DEFAULT_KEEP_TICKS,
) -> int:
    """Delete production_applied reports older than ``current_tick - keep_ticks``.

    Returns the number of files removed. Safe to call every tick; a no-op until
    the world is older than the retention window. Deterministic: the set of
    deleted files depends only on tick numbers, not wall-clock or mtime.
    """
    if reports_dir is None:
        return 0
    rd = Path(reports_dir)
    if not rd.is_dir():
        return 0
    try:
        cutoff = int(current_tick) - int(keep_ticks)
    except (TypeError, ValueError):
        return 0
    if cutoff <= 0:
        return 0

    removed = 0
    try:
        with os.scandir(rd) as it:
            for ent in it:
                name = ent.name
                if not name.startswith("production_applied_v1_tick_"):
                    continue
                m = _PRODUCTION_APPLIED_RE.match(name)
                if not m:
                    continue
                if int(m.group(1)) < cutoff:
                    try:
                        os.remove(ent.path)
                        removed += 1
                    except OSError as e:
                        # A concurrent reader/writer may already be gone; the
                        # next tick prunes what remains.
                        _ = e
    except OSError:
        return removed
    return removed
