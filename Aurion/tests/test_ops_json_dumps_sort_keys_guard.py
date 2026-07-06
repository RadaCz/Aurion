from __future__ import annotations

import ast
from pathlib import Path

OPS_ROOTS = ("aurion", "clients", "tools")


def _iter_py_files() -> list[Path]:
    files: list[Path] = []
    for root in OPS_ROOTS:
        base = Path(root)
        if not base.exists():
            continue
        for f in base.rglob("*.py"):
            if "__pycache__" in f.parts:
                continue
            files.append(f)
    return sorted(files)


def _is_json_dumps_or_dump(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        if func.value.id == "json" and func.attr in ("dumps", "dump"):
            return True
    return False


def _has_sort_keys_kw(node: ast.Call) -> bool:
    for kw in node.keywords:
        if kw.arg == "sort_keys":
            return True
    return False


def test_ops_json_dumps_dump_require_sort_keys() -> None:
    """Debt #3 guard (ops scope): any json.dumps/json.dump must include sort_keys.

    Rationale: human-facing outputs must not accidentally become truth inputs.
    sort_keys=True makes output stable and diff-friendly.

    This guard is intentionally scoped to ops/glue code (aurion/clients/tools).
    """

    offenders: list[str] = []
    for f in _iter_py_files():
        src = f.read_text(encoding="utf-8")
        try:
            tree = ast.parse(src, filename=str(f))
        except SyntaxError:
            # If this triggers, the repo is already broken.
            offenders.append(f"{f}:SYNTAX_ERROR")
            continue

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if not _is_json_dumps_or_dump(node):
                continue
            if not _has_sort_keys_kw(node):
                offenders.append(f"{f}:{node.lineno}")

    assert offenders == [], "json.dumps/json.dump missing sort_keys in ops scope: " + ", ".join(offenders)
