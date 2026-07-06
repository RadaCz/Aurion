import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def test_hero_create_idempotent(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Create hero twice (same request id) -> only one hero record
    write_command(str(wd), "alice", "HERO_CREATE", {"class": "warrior"}, client_request_id="hc_1")
    run_tick(str(wd), contract_path=str(contract))

    write_command(str(wd), "alice", "HERO_CREATE", {"class": "warrior"}, client_request_id="hc_2")
    run_tick(str(wd), contract_path=str(contract))

    hp = Path(wd) / "heroes.json"
    data = json.loads(hp.read_text(encoding="utf-8"))
    items = data.get("items") or []
    assert isinstance(items, list)
    heroes = [it for it in items if isinstance(it, dict) and it.get("owner_id") == "alice"]
    assert len(heroes) == 1
    assert heroes[0]["hero_id"] == "hero_alice"


def test_hero_create_invalid_class_rejected_no_state_change(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Invalid class should be rejected and not create heroes.json (or keep it empty)
    write_command(str(wd), "bob", "HERO_CREATE", {"class": "xxx"}, client_request_id="hc_bad")
    r = run_tick(str(wd), contract_path=str(contract))

    hp = Path(wd) / "heroes.json"
    if hp.exists():
        data = json.loads(hp.read_text(encoding="utf-8"))
        items = data.get("items") or []
        assert all((it.get("owner_id") != "bob") for it in (items if isinstance(items, list) else []))
