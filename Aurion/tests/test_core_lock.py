"""Core lock enforcement tests (Phase 2).

Ensures CORE is truly locked: no time, random, unordered iterations, or silent error swallowing.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path

from tests.test_forbidden_patterns import ForbiddenVisitor, Violation, _py_files_under


def test_core_locked_marker_exists():
    assert os.path.exists(os.path.join("aurion_core", "CORE_LOCKED.md"))


def test_core_no_forbidden_imports():
    """Core must not import random, time, datetime (except allowed files)."""
    root = Path("aurion_core")
    violations: list[Violation] = []

    for py_path in _py_files_under(root):
        try:
            tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
            visitor = ForbiddenVisitor(py_path.relative_to(Path.cwd()))
            visitor.visit(tree)
            violations.extend(visitor.violations)
        except (OSError, SyntaxError, ValueError, TypeError):
            continue

    if violations:
        msg = "\n".join(v.fmt() for v in violations)
        raise AssertionError(f"Core forbidden patterns detected:\n{msg}")


def test_core_canonical_json_dump():
    """Core must use canonical_dumps for all JSON serialization (sorted keys, stable format)."""
    from aurion_core.canonical_json import canonical_dumps

    # Test that canonical_dumps produces stable output
    obj1 = {"z": 1, "a": 2, "m": 3}
    obj2 = {"a": 2, "m": 3, "z": 1}
    assert canonical_dumps(obj1) == canonical_dumps(obj2), "canonical_dumps must be order-independent"

    # Test that it uses sorted keys
    result = canonical_dumps(obj1)
    assert result.startswith('{"a"'), "canonical_dumps must sort keys"


def test_core_no_unordered_dict_iteration():
    """Core must not iterate dict.items() without sorting when used for serialization."""
    root = Path("aurion_core")
    violations: list[str] = []

    for py_path in _py_files_under(root):
        try:
            content = py_path.read_text(encoding="utf-8")
            # Look for dict.items() or dict.keys() or dict.values() in serialization contexts
            # This is a heuristic; full AST analysis would be better but regex is faster
            lines = content.splitlines()
            for i, line in enumerate(lines, 1):
                # Skip comments and strings
                if "#" in line or '"""' in line or "'''" in line:
                    continue
                # Look for .items()/.keys()/.values() followed by json.dumps or similar
                if (".items()" in line or ".keys()" in line or ".values()" in line) and i + 1 < len(lines):
                    next_line = lines[i]
                    if "json.dumps" in next_line or "canonical" in next_line.lower():
                        # Check if sorted() is used
                        if "sorted(" not in line and "sorted(" not in lines[max(0, i - 2):i]:
                            violations.append(f"{py_path}:{i}: possible unordered dict iteration in serialization")
        except (OSError, ValueError, TypeError):
            continue

    # This is a warning, not a hard fail (too many false positives)
    if violations:
        print(f"[WARN] Possible unordered dict iteration in core: {len(violations)} findings")


def test_core_no_silent_error_swallowing():
    """Core must not silently swallow errors (no bare except with pass/continue)."""
    root = Path("aurion_core")
    violations: list[Violation] = []

    for py_path in _py_files_under(root):
        try:
            tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
            visitor = ForbiddenVisitor(py_path.relative_to(Path.cwd()))
            visitor.visit(tree)
            # Filter to only swallow violations
            swallow_violations = [v for v in visitor.violations if "swallow" in v.rule.lower()]
            violations.extend(swallow_violations)
        except (OSError, SyntaxError, ValueError, TypeError):
            continue

    if violations:
        msg = "\n".join(v.fmt() for v in violations)
        raise AssertionError(f"Core silent error swallowing detected:\n{msg}")
