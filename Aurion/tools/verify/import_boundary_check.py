from __future__ import annotations

import ast
import argparse
from pathlib import Path
from typing import Iterable, List, Set, Tuple


FORBIDDEN_TOPLEVEL_IMPORTS: Set[str] = {
    "clients",
    "tools",
    "scripts",
    "deploy",
    "aurion_web",
}


def _iter_py_files(root: Path, rel_dir: str) -> Iterable[Path]:
    base = root / rel_dir
    if not base.exists():
        return []
    return sorted(p for p in base.rglob("*.py") if p.is_file())


def _top_import_name(mod: str) -> str:
    return mod.split(".", 1)[0].strip()


def _scan_file(path: Path) -> List[Tuple[int, str]]:
    """Return list of (lineno, forbidden_import_name)."""
    try:
        src = path.read_text(encoding="utf-8")
    except OSError:
        return [(0, "<unreadable>")]
    try:
        tree = ast.parse(src, filename=str(path))
    except SyntaxError:
        return [(0, "<syntax_error>")]

    hits: List[Tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = _top_import_name(alias.name)
                if top in FORBIDDEN_TOPLEVEL_IMPORTS:
                    hits.append((int(getattr(node, "lineno", 0) or 0), top))
        elif isinstance(node, ast.ImportFrom):
            if not node.module:
                continue
            top = _top_import_name(node.module)
            if top in FORBIDDEN_TOPLEVEL_IMPORTS:
                hits.append((int(getattr(node, "lineno", 0) or 0), top))
    return hits


def check_repo(root: Path) -> List[str]:
    errors: List[str] = []
    for rel in ("aurion_core", "game"):
        for p in _iter_py_files(root, rel):
            hits = _scan_file(p)
            for lineno, top in hits:
                errors.append(f"{p.as_posix()}:{lineno}: forbidden import from truth layer: {top}")
    return errors


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    args = ap.parse_args(argv)
    root = Path(str(args.root)).resolve()
    errs = check_repo(root)
    if errs:
        for e in errs:
            print(e)
        return 2
    print("OK", {"rule": "truth_cannot_import_ops"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
