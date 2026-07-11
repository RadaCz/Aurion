"""Build deterministic public demo ZIP.

This script creates a distributable ZIP of the repository, excluding dev-only
artifacts (tests, caches, logs). The output is deterministic:

- File enumeration is sorted.
- Each ZIP entry uses a fixed timestamp.
- Entry permissions are normalized.
- No wallclock or randomness is used.

Default output: RELEASE/public_demo_latest.zip

Usage
-----
python scripts/release/build_public_demo_zip.py
python scripts/release/build_public_demo_zip.py --out RELEASE/public_demo_latest.zip

Exit codes
----------
0: success
2: invalid arguments
3: I/O failure
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import stat
import zipfile


_FIXED_ZIP_DT = (1980, 1, 1, 0, 0, 0)


def _should_exclude(rel_posix: str) -> bool:
    """Return True if path should be excluded from public demo ZIP."""
    # Normalize
    p = rel_posix

    # Exclude any dotfile/dotdir path segment (defense in depth: this is a
    # distributable meant for external testers, never internal dev notes,
    # agent-session scratch state, owner stash/backup snapshots, or secrets
    # like a stray .env). A real build leaked .agents/ (internal WORKLOG/
    # DECISIONS/STATE notes) and what looked like private stash/backup
    # artifacts (.c82_owner_stash/, .d131_full_service.py.bak) before this
    # rule existed — none of that is needed to run the demo.
    for part in p.split("/"):
        if part.startswith("."):
            return True

    # Exclude dev-only roots
    excluded_prefixes = (
        "tests/",
        "RELEASE/",
        "game_work_world_v1/",
        "__pycache__/",
        ".pytest_cache/",
        ".git/",
        "logs/",
        "tmp/",
        "sd_runs/",
        "timeout/",
        "reports/",
    )
    for pref in excluded_prefixes:
        if p.startswith(pref):
            return True

    # Exclude caches anywhere
    if "/__pycache__/" in p:
        return True

    # Exclude compiled/binary leftovers
    excluded_suffixes = (
        ".pyc",
        ".pyo",
        ".pyd",
        ".so",
        ".dll",
        ".exe",
        ".log",
        ".bak",
    )
    for suf in excluded_suffixes:
        if p.endswith(suf):
            return True

    return False


def _iter_files(repo_root: Path) -> list[Path]:
    """Enumerate included files deterministically."""
    files: list[Path] = []
    for path in repo_root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(repo_root).as_posix()
        if _should_exclude(rel):
            continue
        files.append(path)

    # Deterministic order
    files.sort(key=lambda p: p.relative_to(repo_root).as_posix())
    return files


def _zipinfo_for(rel_posix: str, mode: int) -> zipfile.ZipInfo:
    zi = zipfile.ZipInfo(filename=rel_posix, date_time=_FIXED_ZIP_DT)
    # Store permission bits in external_attr (upper 16 bits). Keep it stable.
    # Regular files get 0644 or 0755 if executable.
    zi.external_attr = (mode & 0xFFFF) << 16
    zi.compress_type = zipfile.ZIP_DEFLATED
    return zi


def build_public_demo_zip(repo_root: Path, out_zip: Path) -> None:
    out_zip.parent.mkdir(parents=True, exist_ok=True)

    files = _iter_files(repo_root)

    # Write atomically: write to temp, then replace.
    tmp_zip = out_zip.with_suffix(out_zip.suffix + ".tmp")
    if tmp_zip.exists():
        tmp_zip.unlink()

    with zipfile.ZipFile(tmp_zip, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fpath in files:
            rel = fpath.relative_to(repo_root).as_posix()

            st = fpath.stat()
            # Normalize executable bit
            is_exec = bool(st.st_mode & stat.S_IXUSR)
            mode = 0o755 if is_exec else 0o644

            zi = _zipinfo_for(rel, mode)
            data = fpath.read_bytes()
            zf.writestr(zi, data)

    # Replace output
    if out_zip.exists():
        out_zip.unlink()
    tmp_zip.rename(out_zip)


def _parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(add_help=True)
    p.add_argument(
        "--out",
        type=str,
        default="RELEASE/public_demo_latest.zip",
        help="Output zip path (default: RELEASE/public_demo_latest.zip)",
    )
    return p.parse_args(argv)


def main(argv: list[str]) -> int:
    ns = _parse_args(argv)
    repo_root = Path(__file__).resolve().parents[2]
    out_zip = Path(ns.out)
    try:
        build_public_demo_zip(repo_root=repo_root, out_zip=repo_root / out_zip)
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        print(f"[build_public_demo_zip] ERROR: {type(e).__name__}: {e}")
        return 3

    print(f"[build_public_demo_zip] OK: {(repo_root / out_zip).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(os.sys.argv[1:]))
