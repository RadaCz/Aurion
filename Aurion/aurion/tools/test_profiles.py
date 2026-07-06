"""aurion.tools.test_profiles

Deterministic test *profiles* for Aurion ops tooling.

Aurion's runtime truth is guarded by tests and validators.
To keep iteration cost bounded, the project uses a small set of
curated test profiles.

Design constraints
------------------
* Profiles MUST be deterministic.
* Profiles MUST be stable over time (avoid implicit discovery).
* Profiles MUST NOT include legacy snapshots.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class TestProfile:
    """A pytest invocation description."""

    name: str
    pytest_args: List[str]


def get_profiles() -> Dict[str, TestProfile]:
    """Return mapping name -> profile.

    NOTE: Keep these lists explicit. If you add new core guard tests,
    add them here deliberately.
    """

    core_smoke_files = [
        # Determinism / canonical JSON guards
        "tests/test_canonical_json_bytes.py",
        "tests/test_ops_json_dumps_sort_keys_guard.py",
        "tests/test_ops_json_outputs_canonical_params.py",
        "tests/test_forbidden_patterns.py",
        # Autopilot loop sanity
        "tests/test_backlog_loop_cli.py",
    ]

    return {
        "core_smoke": TestProfile(name="core_smoke", pytest_args=["-q", *core_smoke_files]),
        # "core_full" intentionally excludes longrun/soak tests.
        "core_full": TestProfile(name="core_full", pytest_args=["-q", "-m", "not longrun", "tests"]),
        "all": TestProfile(name="all", pytest_args=["-q"]),
    }
