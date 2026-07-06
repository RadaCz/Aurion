from __future__ import annotations

import ast
from pathlib import Path


def _is_true(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and node.value is True


def _call_uses_sort_keys_true(call: ast.Call) -> bool:
    for kw in call.keywords:
        if kw.arg == "sort_keys" and _is_true(kw.value):
            return True
    return False


def _iter_py_files(repo_root: Path):
    # Strict scope: anything that persists audit/registry/contracts.
    targets = [
        repo_root / "aurion_core",
        repo_root / "aurion" / "patches",
        repo_root / "aurion" / "contract_tools.py",
    ]
    for t in targets:
        if t.is_file():
            yield t
        else:
            for p in t.rglob("*.py"):
                yield p


def test_persisted_json_must_use_sort_keys_true():
    repo_root = Path(__file__).resolve().parents[1]
    offenders = []

    for py in _iter_py_files(repo_root):
        src = py.read_text(encoding="utf-8")
        try:
            tree = ast.parse(src, filename=str(py))
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            fn = node.func
            # json.dump(...)
            is_json_dump = (
                isinstance(fn, ast.Attribute)
                and fn.attr in {"dump", "dumps"}
                and isinstance(fn.value, ast.Name)
                and fn.value.id == "json"
            )
            if not is_json_dump:
                continue

            # Enforce sort_keys=True for these scopes.
            if not _call_uses_sort_keys_true(node):
                # Allow purely ephemeral CLI/debug printing? In scope we scan, none should exist.
                offenders.append(f"{py}:{getattr(node, 'lineno', '?')} json.{fn.attr} missing sort_keys=True")

    assert not offenders, "Found non-canonical json serialization (missing sort_keys=True):\n" + "\n".join(offenders)
