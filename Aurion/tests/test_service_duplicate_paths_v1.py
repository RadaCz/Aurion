"""C4 — service.py duplicate path-branch guard.

Detects paths that appear more than once in the do_GET/do_POST dispatch chain.
Known duplicates from the pre-598 audit are listed in _APPROVED_DUPLICATES as a
fixed allowlist; the test enforces that *no new* duplicates are introduced.
"""
from __future__ import annotations

import re
from pathlib import Path


# Duplicates that existed before the 598 audit (approved, not yet merged).
# Do NOT add to this list — fix the duplicate instead.
_APPROVED_DUPLICATES: frozenset[str] = frozenset(
    {
        # identified in architecture_audit_598.md (2026-06-10)
        "/api/game/dev_balance",
        "/api/game/dev_balance_profile",
        "/api/game/doctor",
        "/api/game/ui/ping",
        "/api/game/weekly/claim",
    }
)


def test_no_new_duplicate_path_branches() -> None:
    src = (
        Path(__file__).parent.parent / "clients" / "game_api" / "service.py"
    ).read_text(encoding="utf-8")

    paths = re.findall(r'if\s+path\s*==\s*"(/[^"]+)"', src)
    seen: dict[str, int] = {}
    for p in paths:
        seen[p] = seen.get(p, 0) + 1

    new_dups = [p for p, n in seen.items() if n > 1 and p not in _APPROVED_DUPLICATES]
    assert not new_dups, (
        "New duplicate path branches introduced in service.py:\n"
        + "\n".join(f"  {p}" for p in sorted(new_dups))
        + "\nEach new API path must appear exactly once. Merge or remove the duplicate."
    )


def test_approved_duplicates_still_exist() -> None:
    """Ensure approved duplicates are eventually cleaned up: test fails when
    a duplicate is removed (so the allowlist stays honest)."""
    src = (
        Path(__file__).parent.parent / "clients" / "game_api" / "service.py"
    ).read_text(encoding="utf-8")

    paths = re.findall(r'if\s+path\s*==\s*"(/[^"]+)"', src)
    seen: dict[str, int] = {}
    for p in paths:
        seen[p] = seen.get(p, 0) + 1

    already_fixed = [p for p in _APPROVED_DUPLICATES if seen.get(p, 0) <= 1]
    assert not already_fixed, (
        "These paths were in the approved-duplicates allowlist but are no longer duplicated "
        "(great!). Remove them from _APPROVED_DUPLICATES in this test:\n"
        + "\n".join(f"  {p}" for p in sorted(already_fixed))
    )
