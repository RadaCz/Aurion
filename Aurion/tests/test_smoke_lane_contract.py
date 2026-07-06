from __future__ import annotations

import ast
from pathlib import Path

import pytest


def _module_has_marker(src: str, marker_name: str) -> bool:
    # Fast path: avoid AST work when marker isn't present in file.
    if f"pytest.mark.{marker_name}" not in src:
        return False
    return True


@pytest.mark.t0
@pytest.mark.smoke
@pytest.mark.contract
def test_smoke_t0_does_not_boot_http_servers() -> None:
    """Contract: t0 smoke is a *pure* fast lane.

    Rationale:
    - t0 smoke must remain stable and very fast.
    - HTTP server boots belong to t1 (E2E smoke) lane.

    This is a structural guard. It prevents accidental drift where a developer tags
    a server-booting test as t0 just because it is "smoke".
    """

    tests_dir = Path(__file__).resolve().parent
    offenders: list[str] = []

    for path in sorted(tests_dir.glob("test_*.py")):
        src = path.read_text(encoding="utf-8")
        if not (_module_has_marker(src, "smoke") and _module_has_marker(src, "t0")):
            continue

        tree = ast.parse(src, filename=str(path))
        imports: set[str] = set()
        names: set[str] = set()

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.add(node.module)
                    for alias in node.names:
                        names.add(alias.name)

        # Disallow common server-boot indicators in t0 smoke.
        if "http.client" in imports:
            offenders.append(f"{path.name}: imports http.client")
            continue
        if "threading" in imports:
            offenders.append(f"{path.name}: imports threading")
            continue
        if "start_game_api_server" in names:
            offenders.append(f"{path.name}: uses start_game_api_server")
            continue
        if "create_server" in names:
            offenders.append(f"{path.name}: references create_server")
            continue

    assert offenders == [], "\n".join(offenders)
