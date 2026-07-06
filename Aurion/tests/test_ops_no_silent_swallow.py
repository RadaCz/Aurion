"""Ops discipline guard.

Purpose:
- Outside LOCKED scopes (aurion_core/game/studio), we still allow broad exception handling
  for resilience, but it must never be silent.

This guard bans *silent swallow* patterns in ops/glue scopes:
- except Exception as e: pass
- except Exception as e: continue
- except Exception as e: return <literal/None>   (unless the handler emits a visible signal)

A "visible signal" is one of:
- print(...)
- logger.<level>(...)
- logging.<level>(...)
- raise

We intentionally keep the rule narrow: it only targets handlers that catch built-in
Exception (i.e. the broadest user-space bucket) in aurion/, clients/, tools/.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Iterable, List, Tuple

OPS_ROOTS = (
    Path("aurion"),
    Path("clients"),
    Path("tools"),
)


def _is_exception_type(t: ast.expr | None) -> bool:
    if t is None:
        return False
    # "except Exception as e"
    if isinstance(t, ast.Name) and t.id == "Exception":
        return True
    # "except (Exception, ... ) as e"
    if isinstance(t, ast.Tuple):
        for el in t.elts:
            if isinstance(el, ast.Name) and el.id == "Exception":
                return True
    return False


def _is_visible_log_call(call: ast.Call) -> bool:
    # print(...)
    if isinstance(call.func, ast.Name) and call.func.id == "print":
        return True

    # logger.<level>(...) or logging.<level>(...)
    if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
        if call.func.value.id in {"logger", "logging"}:
            return True

    return False


def _handler_emits_signal(handler: ast.ExceptHandler) -> bool:
    for node in ast.walk(handler):
        if isinstance(node, ast.Raise):
            return True
        if isinstance(node, ast.Call) and _is_visible_log_call(node):
            return True
    return False


def _handler_has_silent_control(handler: ast.ExceptHandler) -> bool:
    # pass / continue are always silent unless we also emit a signal
    for node in ast.walk(handler):
        if isinstance(node, ast.Pass):
            return True
        if isinstance(node, ast.Continue):
            return True
    return False


def _handler_returns_literal_or_none(handler: ast.ExceptHandler) -> bool:
    for node in ast.walk(handler):
        if isinstance(node, ast.Return):
            if node.value is None:
                return True
            if isinstance(node.value, (ast.Constant, ast.Dict, ast.List, ast.Set, ast.Tuple)):
                return True
    return False


def _iter_py_files(base: Path) -> Iterable[Path]:
    if not base.exists():
        return []
    for p in base.rglob("*.py"):
        # ignore caches if any slipped in
        if "__pycache__" in p.parts:
            continue
        yield p


def _collect_violations() -> List[Tuple[str, int, str]]:
    out: List[Tuple[str, int, str]] = []

    for root in OPS_ROOTS:
        for f in _iter_py_files(root):
            try:
                src = f.read_text(encoding="utf-8")
                tree = ast.parse(src, filename=str(f))
            except (OSError, UnicodeDecodeError, SyntaxError):
                # Other guards cover these; do not treat as a swallow violation.
                continue

            for node in ast.walk(tree):
                if not isinstance(node, ast.Try):
                    continue
                for h in node.handlers:
                    if not isinstance(h, ast.ExceptHandler):
                        continue
                    if not _is_exception_type(h.type):
                        continue
                    # require named exception for visibility
                    if not h.name:
                        out.append((str(f), h.lineno, "except Exception must be named 'as e'"))
                        continue

                    emits = _handler_emits_signal(h)
                    has_silent = _handler_has_silent_control(h)
                    returns_lit = _handler_returns_literal_or_none(h)

                    if has_silent and not emits:
                        out.append((str(f), h.lineno, "silent pass/continue in except Exception"))
                        continue

                    if returns_lit and not emits:
                        out.append((str(f), h.lineno, "silent literal/None return in except Exception"))
                        continue

    return out


def test_ops_no_silent_swallow_exception() -> None:
    violations = _collect_violations()
    assert violations == [], "\n".join([f"{p}:{ln}: {msg}" for p, ln, msg in violations])
