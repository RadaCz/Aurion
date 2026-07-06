import json

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def test_build_legacy_is_rejected_by_default_v1(tmp_path, monkeypatch):
    # Ensure default runtime behavior (legacy BUILD disabled)
    monkeypatch.delenv("AURION_ALLOW_LEGACY_BUILD", raising=False)

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Seed a village
    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    run_tick(str(wd), contract_path=str(contract))

    villages0 = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vid = next(k for k, v in (villages0.get("villages") or {}).items() if v.get("owner_id") == "tg_1")

    # Submit legacy BUILD -> must reject and have no side effects
    write_command(str(wd), "tg_1", "BUILD", {"village_id": vid, "building": "lumberyard"}, client_request_id="b1")
    run_tick(str(wd), contract_path=str(contract))

    events = (wd / "events.jsonl").read_text(encoding="utf-8")
    assert "COMMAND_REJECTED" in events
    assert "legacy_disabled" in events

    villages1 = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v1 = villages1["villages"][vid]
    assert not (v1.get("upgrade") or {}).get("active")
    assert (v1.get("build_queue") or []) == []
