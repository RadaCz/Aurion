from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import pytest
pytestmark = [pytest.mark.t0]

@dataclass(frozen=True)
class Violation:
    path: Path
    line: int
    col: int
    rule: str

    def fmt(self) -> str:
        return f"{self.path.as_posix()}:{self.line}:{self.col}: {self.rule}"

ALLOW_DATETIME_FILES = {
    # Audit modules may use wall-clock and runtime metadata,
    # but the proof/replay hash must ignore these fields.
    Path("aurion_core/audit.py"),
}

ALLOW_SLEEP_FILES = {
    # Studio CLI polling is ops behavior; it must not affect truth/proof.
    Path("studio/production_cli.py"),
}

# Truth-critical files where broad-except swallow is forbidden.
TRUTH_CRITICAL_FILES = {
    Path("aurion_core/truth.py"),
    Path("aurion_core/patch_migrations.py"),
    Path("game/mvp/tick_runner.py"),
    Path("game/mvp/ledger.py"),
    Path("game/mvp/governance.py"),
    Path("game/mvp/market.py"),
}

# Truth-sensitive modules where swallow patterns are not allowed.
STRICT_SWALLOW_GUARD = {
    Path("game/mvp/market.py"),
    Path("game/mvp/ledger.py"),
    Path("game/mvp/governance.py"),
    Path("aurion_core/patch_migrations.py"),
}

def _py_files_under(root: Path) -> List[Path]:
    if not root.exists():
        return []
    out: List[Path] = []
    for p in root.rglob("*.py"):
        # keep scans deterministic and avoid cache/hidden dirs
        parts = set(p.parts)
        if "__pycache__" in parts or ".pytest_cache" in parts:
            continue
        out.append(p)
    return sorted(out)

def _is_name(node: ast.AST, name: str) -> bool:
    return isinstance(node, ast.Name) and node.id == name

def _is_attr_chain(node: ast.AST, chain: Tuple[str, ...]) -> bool:
    """Check attribute chain like ('uuid','uuid4') or ('datetime','datetime','utcnow')."""
    cur: Optional[ast.AST] = node
    for expected in reversed(chain):
        if isinstance(cur, ast.Attribute) and cur.attr == expected:
            cur = cur.value
            continue
        if isinstance(cur, ast.Name) and cur.id == expected and len(chain) == 1:
            return True
        return False
    # if we got here, chain matched fully only if base is Name
    return isinstance(cur, ast.Name) and cur.id == chain[0]

class ForbiddenVisitor(ast.NodeVisitor):
    def __init__(self, rel_path: Path):
        self.rel_path = rel_path
        self.violations: List[Violation] = []
        # Strict swallow guard for entire game/mvp directory (fail-closed policy)
        self.strict_swallow = (len(rel_path.parts) >= 2 and rel_path.parts[0] == "game" and rel_path.parts[1] == "mvp")

    def v(self, node: ast.AST, rule: str) -> None:
        self.violations.append(
            Violation(
                path=self.rel_path,
                line=getattr(node, "lineno", 1),
                col=getattr(node, "col_offset", 0),
                rule=rule,
            )
        )

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            if alias.name == "random":
                self.v(node, "forbidden import: random (core/game)")
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module == "random":
            self.v(node, "forbidden import: from random import ... (core/game)")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        # built-in hash(...)
        if _is_name(node.func, "hash"):
            self.v(node, "forbidden call: built-in hash(...) (nondeterministic)")

        # uuid.uuid4(...)
        if isinstance(node.func, ast.Attribute):
            # os.urandom(...)
            if _is_name(node.func.value, "os") and node.func.attr == "urandom":
                self.v(node, "forbidden call: os.urandom(...) (nondeterministic)")

            # time.time(...)
            if _is_name(node.func.value, "time") and node.func.attr == "time":
                self.v(node, "forbidden call: time.time(...) (wall-clock)")

            # time.sleep(...)
            if _is_name(node.func.value, "time") and node.func.attr == "sleep":
                # Disallow in core/game. Allow only specific ops files.
                if self.rel_path not in ALLOW_SLEEP_FILES:
                    self.v(node, "forbidden call: time.sleep(...) (wall-clock control in locked scopes)")

            # uuid.uuid4(...)
            if _is_name(node.func.value, "uuid") and node.func.attr == "uuid4":
                self.v(node, "forbidden call: uuid.uuid4(...) (nondeterministic)")

            # datetime.now/utcnow (or datetime.datetime.now/utcnow)
            if node.func.attr in {"now", "utcnow"}:
                allowed = self.rel_path in ALLOW_DATETIME_FILES
                # datetime.utcnow() or datetime.now()
                if _is_name(node.func.value, "datetime") and not allowed:
                    self.v(node, f"forbidden call: datetime.{node.func.attr}() (wall-clock)")
                # datetime.datetime.utcnow() etc.
                if isinstance(node.func.value, ast.Attribute) and _is_name(node.func.value.value, "datetime") and node.func.value.attr == "datetime" and not allowed:
                    self.v(node, f"forbidden call: datetime.datetime.{node.func.attr}() (wall-clock)")

        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if self.strict_swallow:
            for stmt in node.body:
                if isinstance(stmt, (ast.Pass, ast.Continue)):
                    self.v(stmt, "forbidden swallow: except ... with pass/continue")
        self.generic_visit(node)

    def visit_Try(self, node: ast.Try) -> None:
        # In truth-critical files, swallow patterns are forbidden.
        if self.rel_path in TRUTH_CRITICAL_FILES:
            for h in node.handlers:
                is_bare = h.type is None
                is_exception = False
                if isinstance(h.type, ast.Name) and h.type.id == "Exception":
                    is_exception = True
                if isinstance(h.type, ast.Tuple):
                    for el in h.type.elts:
                        if isinstance(el, ast.Name) and el.id == "Exception":
                            is_exception = True
                if is_bare or is_exception:
                    for st in h.body:
                        if isinstance(st, ast.Pass):
                            self.v(st, "forbidden swallow: broad except with pass in truth-critical file")
                        if isinstance(st, ast.Continue):
                            self.v(st, "forbidden swallow: broad except with continue in truth-critical file")
                        if isinstance(st, ast.Return):
                            # Returning "default" in truth-critical code is fail-open corruption.
                            if st.value is None:
                                self.v(st, "forbidden swallow: broad except returning None in truth-critical file")
                            if isinstance(st.value, (ast.Dict, ast.List)):
                                self.v(st, "forbidden swallow: broad except returning collection default in truth-critical file")
                            if isinstance(st.value, ast.Constant) and st.value.value in (0, "", False):
                                self.v(st, "forbidden swallow: broad except returning scalar default in truth-critical file")
        self.generic_visit(node)

def test_forbidden_patterns_extended_guard():
    repo = Path(__file__).resolve().parents[1]

    # Scan ONLY the deterministic/locked scopes.
    targets = []
    targets.extend(_py_files_under(repo / "aurion_core"))
    targets.extend(_py_files_under(repo / "game"))
    targets.extend(_py_files_under(repo / "studio"))

    violations: List[Violation] = []
    for p in targets:
        rel = p.relative_to(repo)
        tree = ast.parse(p.read_text(encoding="utf-8"), filename=str(rel))
        v = ForbiddenVisitor(rel)
        v.visit(tree)
        violations.extend(v.violations)

    if violations:
        msg = "\n".join(v.fmt() for v in violations)
        raise AssertionError("Forbidden patterns found:\n" + msg)
