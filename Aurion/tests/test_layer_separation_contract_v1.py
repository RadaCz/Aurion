"""615 — Layer Separation Contract.

Invariants:
  - studio/** must not import game.* (except whitelisted legacy)
  - studio/** must not import clients.game_api.*
  - game/** must not import studio.*
  - clients/game_api/** must not import studio.*
  - tools/unified_product_journey_contract_v1.py is explicitly allowed both sides

Known legacy exceptions (pre-existing, tracked here for forced review):
  - (none) — RESOLVED v642: studio/http_api.py no longer imports game.mvp.reward_pool. The Studio
    payment path now EMITS a StudioRevenueEvent via studio/revenue_outbox.py; game.mvp.reward_pool
    ingests it idempotently (ingest_studio_revenue_outbox) when the pool is read. The dependency is
    inverted: Studio writes data, Game reads it — no cross-layer import.

New violations fail the test. Whitelisted violations are reported but allowed.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _Violation(NamedTuple):
    file: str
    module: str
    direction: str  # "studio->game", "game->studio", etc.


# Whitelisted pre-existing legacy violations.
# Each entry is (relative_file_path_fragment, module_prefix).
# Only NEW violations (not matching any whitelist entry) fail the test.
# EMPTY as of v642: the last Studio->Game import (reward_pool) was removed via the revenue outbox.
_WHITELIST: list[tuple[str, str]] = []

# Files explicitly allowed to cross layer boundaries (proof/orchestration tools).
_ALLOWED_CROSS_LAYER_FILES = {
    "tools/unified_product_journey_contract_v1.py",
    "tools\\unified_product_journey_contract_v1.py",
}


def _is_whitelisted(rel_path: str, module: str) -> bool:
    for wpath, wmod in _WHITELIST:
        if wpath in rel_path and module.startswith(wmod):
            return True
    return False


def _is_cross_layer_allowed(rel_path: str) -> bool:
    return any(rel_path.endswith(a) or rel_path == a for a in _ALLOWED_CROSS_LAYER_FILES)


def _collect_imports(py_path: Path) -> list[str]:
    try:
        src = py_path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(src, str(py_path))
    except (OSError, SyntaxError):
        return []
    mods: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            mods.append(node.module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                mods.append(alias.name)
    return mods


def _scan_violations() -> tuple[list[_Violation], list[_Violation]]:
    new_violations: list[_Violation] = []
    known_violations: list[_Violation] = []

    def _check(root_dir: Path, forbidden_prefixes: list[str], direction: str) -> None:
        if not root_dir.exists():
            return
        for f in sorted(root_dir.rglob("*.py")):
            rel = str(f.relative_to(ROOT)).replace("\\", "/")
            if _is_cross_layer_allowed(rel) or _is_cross_layer_allowed(str(f.relative_to(ROOT))):
                continue
            for mod in _collect_imports(f):
                for prefix in forbidden_prefixes:
                    if mod == prefix or mod.startswith(prefix + "."):
                        v = _Violation(file=rel, module=mod, direction=direction)
                        if _is_whitelisted(str(f.relative_to(ROOT)), mod):
                            known_violations.append(v)
                        else:
                            new_violations.append(v)

    # studio must not import game.* or clients.game_api.*
    _check(ROOT / "studio", ["game", "clients.game_api"], "studio->game")

    # game must not import studio.*
    _check(ROOT / "game", ["studio"], "game->studio")

    # clients/game_api must not import studio.*
    _check(ROOT / "clients" / "game_api", ["studio"], "game_api->studio")

    return new_violations, known_violations


def test_layer_separation_no_new_violations_v1() -> None:
    """No NEW cross-layer imports exist (whitelisted legacy is allowed)."""
    new_violations, known_violations = _scan_violations()

    # Whitelist size must not grow silently.
    assert len(known_violations) <= len(_WHITELIST), (
        f"Whitelist has {len(_WHITELIST)} entries but {len(known_violations)} violations match.\n"
        "Update _WHITELIST if a new exception was intentionally added."
    )

    assert new_violations == [], (
        f"New layer separation violations detected ({len(new_violations)}):\n"
        + "\n".join(f"  {v.direction}: {v.file} imports {v.module}" for v in new_violations)
        + "\nFix imports or add to _WHITELIST with justification."
    )


def test_layer_separation_game_does_not_import_studio_v1() -> None:
    """game/** never imports studio.* (no exceptions needed)."""
    _, _ = _scan_violations()
    violations: list[_Violation] = []
    game_dir = ROOT / "game"
    if game_dir.exists():
        for f in sorted(game_dir.rglob("*.py")):
            rel = str(f.relative_to(ROOT)).replace("\\", "/")
            if _is_cross_layer_allowed(rel):
                continue
            for mod in _collect_imports(f):
                if mod == "studio" or mod.startswith("studio."):
                    violations.append(_Violation(file=rel, module=mod, direction="game->studio"))

    assert violations == [], (
        "game/ imports studio — this must never happen:\n"
        + "\n".join(f"  {v.file} imports {v.module}" for v in violations)
    )
