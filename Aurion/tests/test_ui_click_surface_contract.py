from __future__ import annotations
import pytest

pytestmark = [pytest.mark.ui, pytest.mark.contract]

import re
from pathlib import Path

from tests._ui_contract_sources import read_ui_sources

def _extract_onclick_calls(html: str) -> set[str]:
    calls: set[str] = set()
    for m in re.finditer(r"onclick\s*=\s*\"([^\"]+)\"", html):
        expr = m.group(1)
        # Allow multiple calls separated by ';'
        for n in re.finditer(r"(?:^|;\s*)([A-Za-z_][A-Za-z0-9_]*)\s*\(", expr):
            calls.add(n.group(1))
    return calls

def _extract_global_declarations(source: str) -> set[str]:
    declared: set[str] = set()

    # function foo(...) { ... }
    for m in re.finditer(r"\bfunction\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", source):
        declared.add(m.group(1))

    # async function foo(...) { ... }
    for m in re.finditer(r"\basync\s+function\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", source):
        declared.add(m.group(1))

    # const/let/var foo = ...
    for m in re.finditer(r"\b(?:const|let|var)\s+([A-Za-z_][A-Za-z0-9_]*)\s*=", source):
        declared.add(m.group(1))

    # window.foo = ...
    for m in re.finditer(r"\bwindow\.([A-Za-z_][A-Za-z0-9_]*)\s*=", source):
        declared.add(m.group(1))

    # globalThis.foo = ...
    for m in re.finditer(r"\bglobalThis\.([A-Za-z_][A-Za-z0-9_]*)\s*=", source):
        declared.add(m.group(1))

    return declared

def test_enabled_onclick_handlers_resolve_to_global_symbols() -> None:
    root = Path(__file__).resolve().parents[1]
    html, combined = read_ui_sources(root)

    onclick_calls = _extract_onclick_calls(html)
    declared = _extract_global_declarations(combined)

    missing = sorted([c for c in onclick_calls if c not in declared])
    assert missing == [], f"onclick handlers missing global symbol: {missing}"
