from __future__ import annotations

import ast
from pathlib import Path


PROTECTED_PREFIXES = (
    "aurion_core/",
    "game/",
    "studio/",
    "aurion/",
    "clients/",
    "tools/",
    "tests/",
    "docs/",
    "scripts/",
    "data/",
)


def _is_write_mode(mode: str) -> bool:
    m = str(mode)
    return ("w" in m) or ("a" in m) or ("x" in m)


def _iter_py_files(root: Path, rel_dir: str) -> list[Path]:
    base = root / rel_dir
    if not base.exists():
        return []
    return sorted([p for p in base.rglob("*.py") if p.is_file()])


def _const_str(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return str(node.value)
    return None


def _has_protected_prefix(s: str) -> bool:
    for pref in PROTECTED_PREFIXES:
        if s.startswith(pref):
            return True
    return False


def _violations_in_source(src: str) -> list[str]:
    tree = ast.parse(src)
    out: list[str] = []

    # Track simple: Path("...") -> varname mapping
    path_consts: dict[str, str] = {}

    for node in ast.walk(tree):
        # Capture: x = Path("foo/bar")
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            t = node.targets[0]
            if isinstance(t, ast.Name) and isinstance(node.value, ast.Call):
                call = node.value
                if isinstance(call.func, ast.Name) and call.func.id == "Path" and len(call.args) >= 1:
                    s = _const_str(call.args[0])
                    if s is not None:
                        path_consts[t.id] = s

        # open("...") with write mode
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
            if len(node.args) >= 2:
                p0 = _const_str(node.args[0])
                m1 = _const_str(node.args[1])
                if p0 is not None and m1 is not None and _is_write_mode(m1) and _has_protected_prefix(p0):
                    out.append(f"open_write:{p0}")

        # Path("...").write_text/write_bytes or Path("...").open("w")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            attr = node.func
            if isinstance(attr.value, ast.Call) and isinstance(attr.value.func, ast.Name) and attr.value.func.id == "Path":
                if len(attr.value.args) >= 1:
                    p0 = _const_str(attr.value.args[0])
                    if p0 is not None and _has_protected_prefix(p0):
                        if attr.attr in ("write_text", "write_bytes"):
                            out.append(f"path_write:{p0}")
                        if attr.attr == "open" and len(node.args) >= 1:
                            m0 = _const_str(node.args[0])
                            if m0 is not None and _is_write_mode(m0):
                                out.append(f"path_open_write:{p0}")

            # x.write_text / x.open("w") when x is Path("...") const
            if isinstance(attr.value, ast.Name) and attr.value.id in path_consts:
                p0 = path_consts[attr.value.id]
                if _has_protected_prefix(p0):
                    if attr.attr in ("write_text", "write_bytes"):
                        out.append(f"name_write:{p0}")
                    if attr.attr == "open" and len(node.args) >= 1:
                        m0 = _const_str(node.args[0])
                        if m0 is not None and _is_write_mode(m0):
                            out.append(f"name_open_write:{p0}")

    return sorted(set(out))


def test_ops_scope_does_not_write_into_repo_code_roots_via_literal_paths() -> None:
    """OPS boundary: forbid literal writes into repo code/docs roots.

    This test is intentionally conservative: it only catches *literal* paths.
    Workdirs and configurable paths are handled by runtime guards.
    """

    repo = Path(__file__).resolve().parents[1]
    offenders: list[str] = []

    for rel in ("aurion", "clients", "tools"):
        for p in _iter_py_files(repo, rel):
            src = p.read_text(encoding="utf-8")
            v = _violations_in_source(src)
            if v:
                offenders.append(f"{p.as_posix()} -> {v}")

    assert offenders == [], "Literal repo-root writes detected in ops scope:\n" + "\n".join(offenders)
