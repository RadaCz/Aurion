"""C8.3 — authoritative defense lifecycle + wall/train consequence parity."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import run_tick


@pytest.fixture
def wd():
    with tempfile.TemporaryDirectory() as td:
        yield Path(td)


def _read(wd: Path, name: str):
    p = wd / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _events(wd: Path, etype: str):
    p = wd / "events.jsonl"
    if not p.exists():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        e = json.loads(ln)
        if e.get("type") == etype:
            out.append(e)
    return out


def _tick(wd: Path) -> int:
    return int((_read(wd, "world.json") or {}).get("tick") or 0)


def _advance_to(wd: Path, target: int) -> None:
    while _tick(wd) < target:
        run_tick(str(wd), "")


def _boot(wd: Path, *, threat: int = 100, food: int = 500):
    (wd / "world.json").write_text(json.dumps(
        {"schema": "world_v0", "seed": "c83", "tick": 0, "season": {"season_id": "S1", "end_tick": 9999}}),
        encoding="utf-8")
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "reg")
    run_tick(str(wd), "")
    vs = _read(wd, "villages.json")
    vid = sorted(vs["villages"].keys())[0]
    vs["villages"][vid].setdefault("resources", {})["food"] = int(food)
    vs["villages"][vid]["resources"]["wood"] = 500
    vs["villages"][vid]["resources"]["clay"] = 500
    vs["villages"][vid]["resources"]["iron"] = 500
    (wd / "villages.json").write_text(json.dumps(vs), encoding="utf-8")
    w = _read(wd, "world.json")
    w.setdefault("threat", {}).setdefault("by_player", {})["p1"] = int(threat)
    (wd / "world.json").write_text(json.dumps(w), encoding="utf-8")
    run_tick(str(wd), "")
    retal = _events(wd, "RETALIATION_RESOLVE")
    assert len(retal) == 1
    return vid, retal[0]


def _defense_api(wd: Path, tick: int | None = None):
    from game.mvp.threat_retaliation_v1 import load_pending, defense_projection, defense_lifecycle_outcome
    world = _read(wd, "world.json")
    villages = _read(wd, "villages.json")
    t = int(tick if tick is not None else _tick(wd))
    load_pending(wd, world, t, reconcile=True)
    proj = defense_projection(world, villages, "p1", t, workdir=wd)
    lc = defense_lifecycle_outcome(wd, world, "p1", t)
    return proj, lc


def test_lifecycle_cancelled_vs_resolved(wd):
    from game.mvp.threat_retaliation_v1 import defense_lifecycle_outcome, load_pending

    vid, retal = _boot(wd, threat=60, food=100)
    write_command(str(wd), "p1", "PATROL", {"village_id": vid}, "pat1")
    run_tick(str(wd), "")
    world = _read(wd, "world.json")
    lc = defense_lifecycle_outcome(wd, world, "p1", _tick(wd))
    assert lc["phase"] == "cancelled"
    assert lc["outcome"] == "cancelled"
    assert lc.get("report_kind") == "RETALIATION_CANCELLED"
    assert not list((wd / "reports").glob("battle_retal_*.json"))

    _advance_to(wd, int(retal["execute_tick"]) + 1)
    world = _read(wd, "world.json")
    load_pending(wd, world, _tick(wd), reconcile=True)
    lc2 = defense_lifecycle_outcome(wd, world, "p1", _tick(wd))
    assert lc2["phase"] == "cancelled"
    assert len(_events(wd, "RETALIATION_CANCELLED")) == 1
    assert len([e for e in _events(wd, "RETALIATION_RESOLVE") if e["id"] not in (lc2.get("retaliation_id"),)]) == 0


def test_wall_committed_projection_and_battle(wd):
    vid, retal = _boot(wd)
    proj0, _ = _defense_api(wd)
    assert proj0 is not None
    wall_proj = int((proj0.get("wall") or {}).get("defense_delta") or 0)
    write_command(str(wd), "p1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "wall"}, "bw1")
    run_tick(str(wd), "")
    proj1, _ = _defense_api(wd)
    committed = proj1.get("committed") or {}
    assert committed.get("kind") == "wall"
    assert committed.get("action") == "VILLAGE_BUILD_START"
    assert committed.get("status") in ("active", "queued", "completed")
    bq = _read(wd, "villages.json")["villages"][vid].get("build_queue") or []
    ba = _read(wd, "villages.json")["villages"][vid].get("build_active") or {}
    assert ba.get("active") or any(j.get("building") == "wall" for j in bq if isinstance(j, dict))
    _advance_to(wd, int(retal["execute_tick"]) + 1)
    reps = list((wd / "reports").glob("battle_retal_*.json"))
    assert len(reps) == 1
    world = _read(wd, "world.json")
    from game.mvp.threat_retaliation_v1 import defense_lifecycle_outcome
    lc = defense_lifecycle_outcome(wd, world, "p1", _tick(wd))
    assert lc["phase"] == "resolved"
    assert lc.get("report_kind") == "RETALIATION_RESULT"
    assert len(_events(wd, "RETALIATION_CANCELLED")) == 0
    vs = _read(wd, "villages.json")["villages"][vid]
    wall = (vs.get("buildings") or {}).get("wall")
    wlev = int(wall.get("level") or 0) if isinstance(wall, dict) else int(wall or 0)
    assert wlev >= 1
    if wall_proj > 0 and committed.get("completes_before_attack"):
        assert int(committed.get("defense_delta") or 0) == wall_proj


def test_train_committed_five_militia_battle(wd):
    vid, retal = _boot(wd)
    proj0, _ = _defense_api(wd)
    train_delta = int((proj0.get("training") or {}).get("defense_delta") or 0)
    write_command(str(wd), "p1", "TRAIN", {"village_id": vid, "unit": "militia", "count": 5}, "tr1")
    run_tick(str(wd), "")
    proj1, _ = _defense_api(wd)
    committed = proj1.get("committed") or {}
    assert committed.get("kind") == "train"
    assert committed.get("action") == "TRAIN"
    assert int(committed.get("amount") or 0) == 5
    tq = _read(wd, "villages.json")["villages"][vid].get("train_queue") or []
    assert len(tq) >= 1
    militia_before = int((_read(wd, "villages.json")["villages"][vid].get("troops") or {}).get("militia") or 0)
    _advance_to(wd, int(committed.get("completion_tick") or retal["execute_tick"]) + 1)
    militia_mid = int((_read(wd, "villages.json")["villages"][vid].get("troops") or {}).get("militia") or 0)
    if committed.get("completes_before_attack"):
        assert militia_mid >= militia_before + 5
    _advance_to(wd, int(retal["execute_tick"]) + 1)
    reps = list((wd / "reports").glob("battle_retal_*.json"))
    assert len(reps) == 1
    from game.mvp.threat_retaliation_v1 import defense_lifecycle_outcome
    lc = defense_lifecycle_outcome(wd, _read(wd, "world.json"), "p1", _tick(wd))
    assert lc["phase"] == "resolved"
    if train_delta > 0 and committed.get("completes_before_attack"):
        assert int(committed.get("defense_delta") or 0) == train_delta


def test_no_action_resolves_once_with_battle_report(wd):
    vid, retal = _boot(wd)
    def0 = int((_defense_api(wd)[0].get("current_defense") or {}).get("defense_power") or 0)
    _advance_to(wd, int(retal["execute_tick"]) + 1)
    reps = list((wd / "reports").glob("battle_retal_*.json"))
    assert len(reps) == 1
    rep = json.loads(reps[0].read_text(encoding="utf-8"))
    from game.mvp.threat_retaliation_v1 import defense_lifecycle_outcome
    lc = defense_lifecycle_outcome(wd, _read(wd, "world.json"), "p1", _tick(wd))
    assert lc["phase"] == "resolved"
    assert len(_events(wd, "RETALIATION_CANCELLED")) == 0
    dloss = lc.get("defender_losses") or {}
    rep_loss = (rep.get("losses") or {}).get("defender") or {}
    for k, v in rep_loss.items():
        if int(v or 0):
            assert int(dloss.get(k) or 0) == int(v)
    loot = lc.get("loot_stolen") or {}
    rep_loot = rep.get("loot") if isinstance(rep.get("loot"), dict) else {}
    for k, v in rep_loot.items():
        if int(v or 0):
            assert int(loot.get(k) or 0) == int(v)
    _ = def0


def test_defense_js_lifecycle_and_close_keys():
    root = Path(__file__).resolve().parents[1]
    js = (root / "aurion_web" / "js" / "defense_decision.js").read_text(encoding="utf-8")
    en = (root / "aurion_web" / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (root / "aurion_web" / "i18n" / "cs.js").read_text(encoding="utf-8")
    assert "defenseLifecycle" in js
    assert "defenseAcceptedPanelHtml" in js
    assert "defense.close" in js
    assert '"defense.close"' in en
    assert '"defense.close"' in cs
    assert "common.close" not in js
