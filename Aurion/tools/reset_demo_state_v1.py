"""Aurion Demo Data Reset v1 (Patch 637).

Cleans demo state so every demo run starts fresh.

ONLY deletes paths matching:
  tmp/demo*
  workdir/demo*  (inside _aurion_work_root)
  reports/demo*  (reports/product_demo_*)

NEVER deletes:
  source files, tests, docs, core manifests, gold files
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from typing import Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.path_policy import guard_repo_write

_SAFE_PREFIXES = ("demo",)
_SAFE_DIRS = (
    ROOT / "tmp",
    ROOT / "reports",
    ROOT.parent / "_aurion_work_root",
)

_NEVER_DELETE = {
    ROOT / "tests",
    ROOT / "tools",
    ROOT / "docs",
    ROOT / "aurion_core",
    ROOT / "game",
    ROOT / "studio",
    ROOT / "clients",
    ROOT / "aurion_web",
    ROOT / "TEST_MANIFEST.json",
}


def _is_safe_to_delete(p: Path) -> bool:
    name = p.name.lower()
    if not any(name.startswith(pf) for pf in _SAFE_PREFIXES):
        return False
    # must be inside one of the safe parent dirs
    for safe_dir in _SAFE_DIRS:
        try:
            p.relative_to(safe_dir)
            return True
        except ValueError:
            pass
    return False


def reset_demo_state(*, dry_run: bool = False) -> dict[str, object]:
    deleted: list[str] = []
    skipped: list[str] = []
    errors: list[str] = []

    candidates: list[Path] = []
    for safe_dir in _SAFE_DIRS:
        if not safe_dir.exists():
            continue
        for child in sorted(safe_dir.iterdir(), key=lambda _p: _p.as_posix()):
            if _is_safe_to_delete(child):
                candidates.append(child)

    for p in sorted(candidates):
        if any(str(p).startswith(str(nd)) for nd in _NEVER_DELETE):
            skipped.append(str(p))
            continue
        try:
            guard_repo_write(p)
        except (PermissionError, ValueError):
            skipped.append(str(p))
            continue

        if dry_run:
            deleted.append(f"[dry-run] {p}")
        else:
            try:
                if p.is_dir():
                    shutil.rmtree(p)
                else:
                    p.unlink()
                deleted.append(str(p))
            except OSError as e:
                errors.append(f"{p}: {e}")

    return {"deleted": deleted, "skipped": skipped, "errors": errors, "dry_run": dry_run}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Demo Data Reset v1")
    parser.add_argument("--dry-run", action="store_true", help="show what would be deleted without deleting")
    args = parser.parse_args(argv)

    result = reset_demo_state(dry_run=args.dry_run)

    prefix = "[dry-run] " if result["dry_run"] else ""
    for p in result["deleted"]:
        print(f"  {prefix}deleted: {p}")
    for p in result["skipped"]:
        print(f"  skipped: {p}")
    for e in result["errors"]:
        print(f"  [!!] error: {e}", file=sys.stderr)

    n = len(result["deleted"])
    print(f"\n[RESET] {prefix}cleaned {n} demo path(s), {len(result['errors'])} error(s)")
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
