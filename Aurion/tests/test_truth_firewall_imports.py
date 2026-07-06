from __future__ import annotations

import ast
from pathlib import Path


FORBIDDEN_TOP_IMPORTS = {
    "aurion",
    "studio",
    "clients",
    "aurion_web",
}


def _iter_py_files(root: Path) -> list[Path]:
    out: list[Path] = []
    for p in root.rglob("*.py"):
        # exclude generated caches
        if "__pycache__" in p.parts:
            continue
        out.append(p)
    return out


def _top_name(mod: str) -> str:
    return mod.split(".", 1)[0]


def _imports_in_file(p: Path) -> set[str]:
    src = p.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(p))
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for n in node.names:
                if isinstance(n.name, str):
                    mods.add(_top_name(n.name))
        elif isinstance(node, ast.ImportFrom):
            if isinstance(node.module, str):
                mods.add(_top_name(node.module))
    return mods


def test_aurion_core_does_not_import_ops_layers() -> None:
    """aurion_core must not depend on orchestrator/studio/clients.

    This enforces the TRUTH/OPS separation at import graph level.
    """

    repo = Path(__file__).resolve().parents[1]
    core = repo / "aurion_core"
    assert core.is_dir()

    violations: list[str] = []
    for p in _iter_py_files(core):
        mods = _imports_in_file(p)
        bad = sorted(m for m in mods if m in FORBIDDEN_TOP_IMPORTS)
        if bad:
            violations.append(f"{p.relative_to(repo)} -> {bad}")

    assert violations == [], "\n".join(violations)
