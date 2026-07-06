from pathlib import Path
import json
import pytest

from game.mvp.market import create_offer, MarketError


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _mk_workdir(tmp_path: Path) -> str:
    wd = tmp_path / "wd"
    wd.mkdir()
    _write(wd / "world.json", {"schema": "world_v0", "tick": 1})
    _write(wd / "players.json", {"schema": "players_v0", "players": {"p": {"village_id": "v"}}})
    _write(wd / "villages.json", {"schema": "villages_v0", "villages": {"v": {"owner_id": "p", "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}}}})
    return str(wd)


def test_market_invalid_offer_keys(tmp_path: Path):
    wd = _mk_workdir(tmp_path)
    with pytest.raises(MarketError):
        create_offer(wd, player_id="p", give={"gold": 1}, get={"wood": 1})


def test_market_invalid_offer_non_positive(tmp_path: Path):
    wd = _mk_workdir(tmp_path)
    with pytest.raises(MarketError):
        create_offer(wd, player_id="p", give={"wood": 0}, get={"clay": 1})
