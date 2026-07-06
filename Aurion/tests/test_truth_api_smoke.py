from __future__ import annotations
import pytest

pytestmark = [pytest.mark.t1, pytest.mark.smoke, pytest.mark.api]

from pathlib import Path

def test_truth_api_write_and_hash_is_deterministic(tmp_path: Path) -> None:
    """Same inputs must produce same TRUTH bundle hash."""
    from aurion_core.truth_api import apply_truth_writes

    truth_files = ["world.json", "players.json"]

    h1 = apply_truth_writes(
        workdir=tmp_path,
        writes=[
            ("world.json", {"seed": 123, "tick": 0}),
            ("players.json", {"players": {"p1": {"x": 1}}}),
        ],
        truth_files=truth_files,
    )["bundle_hash"]

    h2 = apply_truth_writes(
        workdir=tmp_path,
        writes=[
            ("world.json", {"tick": 0, "seed": 123}),
            ("players.json", {"players": {"p1": {"x": 1}}}),
        ],
        truth_files=truth_files,
    )["bundle_hash"]

    assert isinstance(h1, str) and len(h1) == 64
    assert h1 == h2
