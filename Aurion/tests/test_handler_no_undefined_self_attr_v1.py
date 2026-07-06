"""Guard: HTTP request handlers must not read a self._attr that is never set.

This is the class of bug that real browser use kept surfacing while the suite
stayed green: a handler method reads ``self._read_json`` / ``self._json`` /
``self._workdir`` / ``self._query`` that is never assigned or defined, so the
endpoint crashes with AttributeError (RemoteDisconnected) the first time it is
hit — and no test covered that endpoint.

A static AST scan catches it at author time instead of in a browser. Scoped to
the live HTTP handlers (where an undefined attr == a crashing public endpoint).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = [pytest.mark.t0, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]

_HANDLER_FILES = [
    ROOT / "clients" / "game_api" / "service.py",
    ROOT / "studio" / "http_api.py",
]

# Attributes provided by framework/base classes (BaseHTTPRequestHandler etc.) or
# set through dynamic paths the static scan can't see. Keep this list tiny and
# justified — every entry weakens the guard.
_INHERITED_OK = {
    "_cfg", "_headers_buffer", "_request_session_id", "_sock", "_buffer",
}


def _undefined_self_attr_reads(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    findings: list[str] = []
    for cls in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
        assigned: set[str] = set()
        methods: set[str] = set()
        loads: list[tuple[str, int]] = []
        for node in ast.walk(cls):
            if isinstance(node, ast.FunctionDef):
                methods.add(node.name)
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
                if isinstance(node.ctx, ast.Store):
                    assigned.add(node.attr)
                elif isinstance(node.ctx, ast.Load):
                    loads.append((node.attr, node.lineno))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "setattr":
                a = node.args
                if a and isinstance(a[0], ast.Name) and a[0].id == "self" and len(a) >= 2 and isinstance(a[1], ast.Constant):
                    assigned.add(str(a[1].value))
        for b in cls.body:
            if isinstance(b, ast.AnnAssign) and isinstance(b.target, ast.Name):
                assigned.add(b.target.id)
            if isinstance(b, ast.Assign):
                for t in b.targets:
                    if isinstance(t, ast.Name):
                        assigned.add(t.id)
        seen: set[str] = set()
        for attr, ln in loads:
            if not attr.startswith("_") or attr.startswith("__"):
                continue
            if attr in assigned or attr in methods or attr in _INHERITED_OK or attr in seen:
                continue
            seen.add(attr)
            findings.append(f"{path.relative_to(ROOT).as_posix()}:{ln}: {cls.name} reads self.{attr} (never set)")
    return findings


def test_handlers_have_no_undefined_self_attr_reads() -> None:
    offenders: list[str] = []
    for f in _HANDLER_FILES:
        assert f.exists(), f"handler file missing: {f}"
        offenders.extend(_undefined_self_attr_reads(f))
    assert offenders == [], "Undefined self.<attr> read in an HTTP handler:\n" + "\n".join(offenders)
