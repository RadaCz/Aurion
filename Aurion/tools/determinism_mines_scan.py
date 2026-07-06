"""
Determinism mines scan (static).

Guards against common nondeterministic filesystem enumeration patterns:
  - os.listdir(...) without sorted(...)
  - glob.glob(...) without sorted(...)
  - Path.rglob(...) without sorted(...)
  - Path.glob(...) without sorted(...)
  - Path.iterdir(...) without sorted(...)

Scope: python sources under repo root (aurion_core/, game/, studio/, tools/).
This tool is used by a smoke test to fail fast.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List, Tuple


def _iter_py_files(repo_root: Path) -> List[Path]:
    roots = [repo_root / "aurion_core", repo_root / "game", repo_root / "studio", repo_root / "tools"]
    out: List[Path] = []
    for r in roots:
        if not r.exists():
            continue
        for p in sorted(r.rglob("*.py"), key=lambda _p: _p.as_posix()):
            out.append(p)
    return sorted(out, key=lambda p: p.as_posix())


def _scan_file(p: Path) -> List[Tuple[int, str]]:
    hits: List[Tuple[int, str]] = []
    txt = p.read_text(encoding="utf-8", errors="strict")
    for i, line in enumerate(txt.splitlines(), start=1):
        # Keep the rule simple and strict:
        # - If you enumerate the filesystem, wrap it in sorted(...) on the SAME LINE.
        # - This avoids multi-line false negatives and is easy to audit.
        if "os.listdir(" in line and "sorted(" not in line:
            hits.append((i, "os.listdir without sorted"))
        if "glob.glob(" in line and "sorted(" not in line:
            hits.append((i, "glob.glob without sorted"))
        if ".rglob(" in line and "sorted(" not in line:
            hits.append((i, "Path.rglob without sorted"))
        if ".glob(" in line and "sorted(" not in line:
            hits.append((i, "Path.glob without sorted"))
        if ".iterdir(" in line and "sorted(" not in line:
            hits.append((i, "Path.iterdir without sorted"))
    return hits


def scan(repo_root: Path) -> Dict[str, List[Tuple[int, str]]]:
    out: Dict[str, List[Tuple[int, str]]] = {}
    for p in _iter_py_files(repo_root):
        hits = _scan_file(p)
        if hits:
            out[p.relative_to(repo_root).as_posix()] = hits
    return out


def main() -> int:
    repo_root = Path(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    findings = scan(repo_root)
    if not findings:
        print("DETERMINISM_MINES_SCAN_OK")
        return 0
    print("DETERMINISM_MINES_SCAN_FAIL")
    for rel, hits in sorted(findings.items(), key=lambda kv: kv[0]):
        for (lineno, msg) in hits:
            print(f"{rel}:{lineno}: {msg}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
