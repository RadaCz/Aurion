"""C3 — service.py size contract.

service.py must not grow beyond the GREEN-598 baseline without explicit audit
approval.  To raise the limit: update _BASELINE below AND add an audit note in
docs/SERVICE_PY_RULES.md.
"""
from __future__ import annotations

from pathlib import Path


_BASELINE = 14302  # v657 (2026-06-24): RATCHETED DOWN from 14473 after extracting the quick/* POST
                   # routes to clients/game_api/quick_actions_route.py (-221 lines). Do not raise it
                   # back — extract, don't inline. See docs/SERVICE_PY_RULES.md.
_GRACE = 50        # allow trivial whitespace / comment edits


def test_service_py_line_count_does_not_grow() -> None:
    path = Path(__file__).parent.parent / "clients" / "game_api" / "service.py"
    actual = len(path.read_text(encoding="utf-8").splitlines())
    assert actual <= _BASELINE + _GRACE, (
        f"service.py grew from {_BASELINE} to {actual} lines (+{actual - _BASELINE}). "
        "Add an audit note to docs/SERVICE_PY_RULES.md and update _BASELINE in this test."
    )
