import json

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def test_build_rejected_without_resources_then_queued_when_paid(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Seed village
    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    run_tick(str(wd), contract_path=str(contract))

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vid = next(k for k, v in (villages.get("villages") or {}).items() if v.get("owner_id") == "tg_1")

    # Force resources to zero to guarantee rejection regardless of seeding defaults.
    v0 = villages["villages"][vid]
    v0.setdefault("resources", {})
    for k in ("wood", "clay", "iron", "food"):
        v0["resources"][k] = 0
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Try VILLAGE_BUILD_START with zero resources -> must reject insufficient_resources
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "lumberyard"}, client_request_id="b0")
    run_tick(str(wd), contract_path=str(contract))
    events = (wd / "events.jsonl").read_text(encoding="utf-8")
    assert "COMMAND_REJECTED" in events
    assert "insufficient_resources" in events

    # Give resources directly (beta MVP) and try again -> should queue
    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = villages["villages"][vid]
    v.setdefault("resources", {})
    for k in ("wood", "clay", "iron", "food"):
        v["resources"][k] = 999
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "lumberyard"}, client_request_id="b1")
    run_tick(str(wd), contract_path=str(contract))

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = villages["villages"][vid]
    a = v.get("build_active")
    assert isinstance(a, dict) and a.get("active") is True
    assert str(a.get("building") or "") == "lumberyard"
