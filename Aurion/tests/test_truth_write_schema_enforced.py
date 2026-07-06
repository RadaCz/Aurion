from __future__ import annotations

from pathlib import Path
import tempfile

import pytest

from game.mvp.tick_runner import _write_json


def test_truth_write_enforces_schema_for_world_json() -> None:
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "world.json"
        with pytest.raises(Exception):
            _write_json(p, {})
