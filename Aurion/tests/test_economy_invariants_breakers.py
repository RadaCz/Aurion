from __future__ import annotations

import json
from pathlib import Path

from tools.economy_invariants import check_workdir


def _write_json(p: Path, obj: object) -> None:
    p.write_text(
        json.dumps(obj, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
        newline="\n",
    )


def test_economy_invariants_detect_negative_resource(tmp_path: Path) -> None:
    _write_json(tmp_path / "world.json", {"params": {"resource_cap": 500}})
    _write_json(
        tmp_path / "villages.json",
        {
            "villages": {
                "v1": {
                    "resources": {"wood": -1, "clay": 0, "iron": 0, "food": 0},
                    "buildings": {},
                    "storage_bonus": 0,
                }
            }
        },
    )

    rep = check_workdir(str(tmp_path))
    assert rep.get("ok") is False
    problems = rep.get("problems")
    assert isinstance(problems, list)
    assert any((p.get("kind") == "negative_resource") for p in problems)


def test_economy_invariants_detect_resource_over_cap(tmp_path: Path) -> None:
    _write_json(tmp_path / "world.json", {"params": {"resource_cap": 500}})
    _write_json(
        tmp_path / "villages.json",
        {
            "villages": {
                "v1": {
                    "resources": {"wood": 9999, "clay": 0, "iron": 0, "food": 0},
                    "buildings": {"warehouse": 0},
                    "storage_bonus": 0,
                }
            }
        },
    )

    rep = check_workdir(str(tmp_path))
    assert rep.get("ok") is False
    problems = rep.get("problems")
    assert isinstance(problems, list)
    assert any((p.get("kind") == "resource_over_cap") for p in problems)
