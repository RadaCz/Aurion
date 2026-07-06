from pathlib import Path
import json

import pytest

from game.mvp.alliances import create_alliance, join_alliance, leave_alliance, roster, AllianceError


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _mk_workdir(tmp_path: Path) -> str:
    wd = tmp_path / "wd"
    wd.mkdir()
    # empty alliances state
    _write(wd / "alliances.json", {"schema": "alliances_v0", "alliances": {}, "member_of": {}})
    return str(wd)


def test_alliance_join_leave_roster(tmp_path: Path):
    wd = _mk_workdir(tmp_path)
    res = create_alliance(wd, player_id="p1", tag="AB", name="Alpha")
    assert res["ok"] is True

    res2 = join_alliance(wd, player_id="p2", tag="AB")
    assert res2["ok"] is True

    mem = roster(wd, tag="AB")
    assert mem == ["p1", "p2"]

    left = leave_alliance(wd, player_id="p2")
    assert left["left"] is True
    mem2 = roster(wd, tag="AB")
    assert mem2 == ["p1"]


def test_alliance_tag_uniqueness(tmp_path: Path):
    wd = _mk_workdir(tmp_path)
    create_alliance(wd, player_id="p1", tag="AB", name="Alpha")
    with pytest.raises(AllianceError):
        create_alliance(wd, player_id="p2", tag="AB", name="Beta")
