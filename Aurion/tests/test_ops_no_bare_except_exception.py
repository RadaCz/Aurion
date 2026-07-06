from __future__ import annotations

import re
from pathlib import Path


_PATTERN = re.compile(r"\bexcept\s+Exception\s*:\s*(?!#)")
_PATTERN_AS = re.compile(r"\bexcept\s+Exception\s+as\s+")


def _scan_py_files(root: Path) -> list[tuple[str, int, str]]:
    hits: list[tuple[str, int, str]] = []
    for p in sorted(root.rglob("*.py")):
        rel = p.as_posix()
        # Skip virtualenv / cache folders defensively
        if any(seg in rel for seg in (".venv", "__pycache__")):
            continue
        txt = p.read_text(encoding="utf-8")
        for i, line in enumerate(txt.splitlines(), start=1):
            if _PATTERN.search(line) and not _PATTERN_AS.search(line):
                hits.append((rel, i, line.strip()))
    return hits


def test_ops_no_bare_except_exception() -> None:
    """OPS discipline gate: forbid bare 'except Exception:' outside LOCKED code.

    LOCKED scopes already forbid it entirely. For ops/glue, we allow 'except Exception as e:'
    only when it surfaces the error (logging/return code). Bare 'except Exception:' is almost
    always silent swallow or opaque corruption.
    """
    repo = Path(__file__).resolve().parents[1]
    roots = [repo / "aurion", repo / "clients", repo / "tools"]
    hits: list[tuple[str, int, str]] = []
    for r in roots:
        if r.exists():
            hits.extend(_scan_py_files(r))

    assert hits == [], "Bare 'except Exception:' found:\n" + "\n".join(
        f"{rel}:{ln}: {src}" for rel, ln, src in hits[:200]
    )
