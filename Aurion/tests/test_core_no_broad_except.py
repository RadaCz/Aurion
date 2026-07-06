from __future__ import annotations

import re
from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_core_no_broad_except_in_locked_paths() -> None:
    """Locked paths must not contain broad exception handling.

    This is a guard against silent runtime corruption.
    """

    repo = _repo_root()

    # Keep the scan tight to avoid slow test runs.
    locked_roots = [
        repo / "aurion_core",
        repo / "studio",
        repo / "game" / "mvp",
        repo / "clients" / "game_api",
    ]

    patterns = [
        re.compile(r"\bexcept\s+Exception\s*:", re.MULTILINE),
        re.compile(r"\bexcept\s*:\s*$", re.MULTILINE),
        re.compile(r"\bexcept\s+BaseException\s*:", re.MULTILINE),
    ]

    offenders: list[str] = []
    for root in locked_roots:
        if not root.exists():
            continue
        for p in sorted(root.rglob("*.py"), key=lambda x: str(x.as_posix())):
            txt = _read_text(p)
            for pat in patterns:
                if pat.search(txt) is not None:
                    rel = str(p.relative_to(repo)).replace("\\", "/")
                    offenders.append(rel)
                    break

    assert offenders == [], f"Broad exception handling found in locked paths: {offenders}"
