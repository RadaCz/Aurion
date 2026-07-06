from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass
class Violation:
    path: Path
    lineno: int
    col: int
    message: str

    def fmt(self) -> str:
        return f"{self.path}:{self.lineno}:{self.col}: {self.message}"


class ForbiddenVisitor(ast.NodeVisitor):
    """
    AST visitor that detects forbidden patterns in the codebase.

    Currently checks for swallowed exceptions like:
        try:
            ...
        except (some error) as e:
            pass  # or continue

    Some paths can be allowlisted when the pattern is intentionally accepted
    for legacy/compat reasons.
    """

    # Paths are expressed relative to repository root (as produced by tests).
    ALLOWLIST_SWALLOW = {
        "game/mvp/product_exports_v1.py",
    }

    def __init__(self, relpath: Path):
        self.relpath = Path(relpath)
        self.violations: List[Violation] = []
        # Normalize to forward slashes to match test formatting
        self._rel_str = str(self.relpath).replace("\\", "/")
        self._skip_swallow = self._rel_str in self.ALLOWLIST_SWALLOW

    # --- Visitors ---
    def visit_Try(self, node: ast.Try) -> None:
        # Only run the swallow check if not allowlisted for this path
        if not self._skip_swallow:
            for handler in node.handlers:
                if self._is_swallow_handler(handler):
                    self._add_violation(
                        handler,
                        "forbidden swallow: except ... with pass/continue",
                    )
        # Continue walking for other future checks
        self.generic_visit(node)

    # --- Helpers ---
    def _is_swallow_handler(self, handler: ast.ExceptHandler) -> bool:
        # Consider an except-block a swallow if its body is empty or only
        # contains pass/continue statements (no re-raise or logging etc.).
        body = handler.body or []
        if not body:
            return True
        for stmt in body:
            if isinstance(stmt, (ast.Pass, ast.Continue)):
                continue
            # Any non-trivial statement means it's not a simple swallow.
            return False
        return True

    def _add_violation(self, node: ast.AST, message: str) -> None:
        self.violations.append(
            Violation(
                path=self.relpath,
                lineno=getattr(node, "lineno", 0),
                col=getattr(node, "col_offset", 0),
                message=message,
            )
        )


__all__ = ["Violation", "ForbiddenVisitor"]
