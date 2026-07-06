from __future__ import annotations

import ast
from pathlib import Path

import pytest


def _read_text_strict(p: Path) -> str:
    data = p.read_text(encoding="utf-8")
    if "\r\n" in data:
        # Normalise for deterministic pattern matching.
        data = data.replace("\r\n", "\n")
    return data


def _iter_test_py_files(tests_root: Path) -> list[Path]:
    files: list[Path] = []
    for p in sorted(tests_root.rglob("test_*.py")):
        if p.is_file():
            files.append(p)
    return files


def _parse_ast(p: Path) -> ast.AST:
    txt = _read_text_strict(p)
    return ast.parse(txt, filename=str(p))


@pytest.mark.t0
@pytest.mark.hygiene
def test_no_time_sleep_or_urllib_in_tests() -> None:
    """Avoid flaky wall-clock sleeps and urllib divergence in the test suite."""
    root = Path(__file__).resolve().parent
    offenders: list[str] = []
    for p in _iter_test_py_files(root):
        if p.name == "test_test_hygiene_guards.py":
            continue
        tree = _parse_ast(p)

        # Disallow importing urllib.request in tests; we standardize on http.client helpers.
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    name = str(alias.name)
                    if name == "urllib.request" or name.startswith("urllib.request"):
                        offenders.append(f"{p.relative_to(root)}: imports {name}")
            elif isinstance(node, ast.ImportFrom):
                mod = str(node.module or "")
                if mod == "urllib.request" or mod.startswith("urllib.request"):
                    offenders.append(f"{p.relative_to(root)}: imports from {mod}")

        # Disallow time.sleep(...) calls (flaky in CI); use probe loops.
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if isinstance(node.func.value, ast.Name) and str(node.func.value.id) == "time" and str(node.func.attr) == "sleep":
                    offenders.append(f"{p.relative_to(root)}: calls time.sleep")
    assert offenders == [], "\n".join(offenders)


@pytest.mark.t0
@pytest.mark.hygiene
def test_no_local_http_helpers_in_tests() -> None:
    """Enforce a single HTTP helper surface for consistency across E2E tests."""
    root = Path(__file__).resolve().parent
    offenders: list[str] = []
    for p in _iter_test_py_files(root):
        # Helpers are allowed to define helpers.
        if "tests/_helpers/" in str(p.as_posix()):
            continue
        if p.name == "test_test_hygiene_guards.py":
            continue
        tree = _parse_ast(p)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                name = str(node.name)
                if name in {"_http_json", "http_json", "http_request"}:
                    offenders.append(f"{p.relative_to(root)}: defines {name}")
    assert offenders == [], "\n".join(offenders)


@pytest.mark.t0
@pytest.mark.hygiene
def test_no_direct_create_server_import_in_tests() -> None:
    """All Game API servers must be started via tests/_helpers/game_api_server.py."""
    root = Path(__file__).resolve().parent
    offenders: list[str] = []
    for p in _iter_test_py_files(root):
        if "tests/_helpers/" in str(p.as_posix()):
            continue
        if p.name == "test_test_hygiene_guards.py":
            continue
        tree = _parse_ast(p)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if str(node.module) != "clients.game_api.service":
                    continue
                for alias in node.names:
                    if str(alias.name) == "create_server":
                        offenders.append(f"{p.relative_to(root)}: imports create_server")
    assert offenders == [], "\n".join(offenders)
