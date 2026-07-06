from __future__ import annotations

import ast
from pathlib import Path

OPS_ROOTS = (Path('aurion'), Path('clients'), Path('tools'))


def _contains_exception_handler(src: str, filename: str) -> bool:
    tree = ast.parse(src, filename=filename)
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            t = node.type
            if isinstance(t, ast.Name) and t.id == 'Exception':
                return True
    return False


def test_ops_do_not_catch_exception_base_type() -> None:
    hits: list[str] = []
    for root in OPS_ROOTS:
        if not root.exists():
            continue
        for p in root.rglob('*.py'):
            src = p.read_text(encoding='utf-8')
            if _contains_exception_handler(src, str(p)):
                hits.append(str(p))
    assert hits == [], f"Exception catch-all in ops scope: {hits}"
