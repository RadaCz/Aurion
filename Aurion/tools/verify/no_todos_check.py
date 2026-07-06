from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Iterable, List, Tuple


_PATTERNS = [
    re.compile(r"\bTODO\b"),
    re.compile(r"\bFIXME\b"),
    re.compile(r"\bXXX\b"),
    re.compile(r"^\s*\.\.\.\s*$", re.MULTILINE),
]


def _iter_files(root: Path, rel_dir: str, *, exts: Tuple[str, ...]) -> Iterable[Path]:
    base = root / rel_dir
    if not base.exists():
        return []
    out: List[Path] = []
    for p in sorted(base.rglob("*"), key=lambda _p: _p.as_posix()):
        if p.is_file() and p.suffix.lower() in exts:
            out.append(p)
    return sorted(out)


def _scan_path(path: Path) -> List[Tuple[int, str]]:
    try:
        txt = path.read_text(encoding="utf-8")
    except OSError:
        return []
    hits: List[Tuple[int, str]] = []
    lines = txt.splitlines()
    for idx, line in enumerate(lines, start=1):
        for pat in _PATTERNS:
            if pat.search(line):
                hits.append((idx, line.strip()))
                break
    return hits


def check_repo(root: Path) -> List[str]:
    errors: List[str] = []
    # Scan core code and canonical docs (exclude docs/archive).
    scan = [
        ("aurion_core", (".py",)),
        ("game", (".py",)),
        ("clients", (".py", ".js", ".html")),
        ("docs", (".md",)),
    ]
    for rel, exts in scan:
        for p in _iter_files(root, rel, exts=exts):
            if "docs/archive" in p.as_posix().replace("\\", "/"):
                continue
            for lineno, frag in _scan_path(p):
                errors.append(f"{p.as_posix()}:{lineno}: forbidden marker: {frag}")
    return errors


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    args = ap.parse_args(argv)
    root = Path(str(args.root)).resolve()
    errs = check_repo(root)
    if errs:
        for e in errs[:200]:
            print(e)
        if len(errs) > 200:
            print(f"and {len(errs) - 200} more")
        return 2
    print("OK", {"rule": "no_todos_fixmes_xxx_or_ellipsis"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
