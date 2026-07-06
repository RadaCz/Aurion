"""One-shot repo doc archive migration (v670 hygiene). Idempotent."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

V_DOC = re.compile(r"^V\d+(_|\.|$)", re.I)
AGENT = re.compile(r"^V\d+_AGENT_REPORT\.md$", re.I)

ARCHIVE_DEV = ROOT / "docs" / "archive" / "development-v8-v36"
ARCHIVE_AGENT = ROOT / "docs" / "archive" / "agent-reports"
PLAYTESTS = ROOT / "reports" / "playtests"
RELEASES = ROOT / "reports" / "releases"


def _move(src: Path, dst: Path) -> bool:
    if not src.is_file():
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        return False
    shutil.move(str(src), str(dst))
    return True


def migrate(*, root: Path | None = None) -> dict[str, int]:
    base = root or ROOT
    stats = {"v_docs": 0, "agent_reports": 0, "playtests": 0}

    docs = base / "docs"
    for p in sorted(docs.glob("*.md")):
        if V_DOC.match(p.name) and p.parent == docs:
            if _move(p, ARCHIVE_DEV / p.name):
                stats["v_docs"] += 1

    for p in sorted(base.glob("V*_AGENT_REPORT.md")):
        if _move(p, ARCHIVE_AGENT / p.name):
            stats["agent_reports"] += 1

    for name in (
        "HUMAN_PLAYTEST_5P_V666.md",
        "HUMAN_PLAYTEST_15MIN_V669.md",
    ):
        src = base / "reports" / name if name.endswith("V666") else docs / name
        if name.endswith("V669"):
            src = docs / name
        if src.is_file():
            if _move(src, PLAYTESTS / name):
                stats["playtests"] += 1

    for name in ("OPEN_ALPHA_PHASES_COMPLETE_V666.md",):
        src = base / "reports" / name
        if src.is_file() and _move(src, RELEASES / name):
            stats.setdefault("releases", 0)
            stats["releases"] += 1

    PLAYTESTS.mkdir(parents=True, exist_ok=True)
    RELEASES.mkdir(parents=True, exist_ok=True)
    return stats


if __name__ == "__main__":
    s = migrate()
    print("archive migration:", s)
