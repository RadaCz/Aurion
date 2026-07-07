"""C8.3.1+ — defense commitment correlation, recovery, bounded UI evidence, read-only GET."""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp import threat_retaliation_v1 as tr
from game.mvp.tick_runner import run_tick

ROOT = Path(__file__).resolve().parents[1]
_NOISE_AFTER_LINES = 2500


@pytest.fixture
def wd():
    with tempfile.TemporaryDirectory() as td:
        yield Path(td)


def _read(wd: Path, name: str):
    p = wd / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _tick(wd: Path) -> int:
    return int((_read(wd, "world.json") or {}).get("tick") or 0)


def _advance_to(wd: Path, target: int) -> None:
    while _tick(wd) < target:
        run_tick(str(wd), "")


def _events_of_type(wd: Path, event_type: str) -> list[dict]:
    out: list[dict] = []
    p = wd / "events.jsonl"
    if not p.exists():
        return out
    for ln in p.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        ev = json.loads(ln)
        if ev.get("type") == event_type:
            out.append(ev)
    return out


def _append_scout_noise_after(wd: Path, n: int = _NOISE_AFTER_LINES) -> None:
    with (wd / "events.jsonl").open("a", encoding="utf-8") as fh:
        for i in range(int(n)):
            fh.write(json.dumps({
                "schema": "event_v0",
                "id": f"noise_after_{i}",
                "type": "SCOUT_REPORT",
                "execute_tick": 1,
                "payload": {"player_id": "p1"},
            }) + "\n")


def _simulate_lost_mirror(world: dict) -> dict:
    world = json.loads(json.dumps(world))
    world.setdefault("retaliation", {})["pending"] = {}
    return world


def _boot(wd: Path, *, threat: int = 100, food: int = 500):
    (wd / "world.json").write_text(json.dumps(
        {"schema": "world_v0", "seed": "c831", "tick": 0, "season": {"season_id": "S1", "end_tick": 9999}}),
        encoding="utf-8")
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "reg")
    run_tick(str(wd), "")
    vs = _read(wd, "villages.json")
    vid = sorted(vs["villages"].keys())[0]
    res = vs["villages"][vid].setdefault("resources", {})
    res.update({"wood": 500, "clay": 500, "iron": 500, "food": int(food)})
    (wd / "villages.json").write_text(json.dumps(vs), encoding="utf-8")
    w = _read(wd, "world.json")
    w.setdefault("threat", {}).setdefault("by_player", {})["p1"] = int(threat)
    (wd / "world.json").write_text(json.dumps(w), encoding="utf-8")
    run_tick(str(wd), "")
    retal = _events_of_type(wd, "RETALIATION_RESOLVE")
    return vid, retal[0]


def _proj(wd: Path):
    world = _read(wd, "world.json")
    villages = _read(wd, "villages.json")
    t = _tick(wd)
    tr.load_pending(wd, world, t, reconcile=True)
    return tr.defense_projection(world, villages, "p1", t, workdir=wd)


def test_pre_warning_militia_not_committed(wd):
    (wd / "world.json").write_text(json.dumps(
        {"schema": "world_v0", "seed": "c831m", "tick": 0, "season": {"season_id": "S1", "end_tick": 9999}}),
        encoding="utf-8")
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "reg")
    run_tick(str(wd), "")
    vs = _read(wd, "villages.json")
    vid = sorted(vs["villages"].keys())[0]
    vs["villages"][vid]["resources"] = {"wood": 500, "clay": 500, "iron": 500, "food": 500}
    (wd / "villages.json").write_text(json.dumps(vs), encoding="utf-8")
    write_command(str(wd), "p1", "TRAIN", {"village_id": vid, "unit": "militia", "count": 5}, "pretr")
    run_tick(str(wd), "")
    w = _read(wd, "world.json")
    w.setdefault("threat", {}).setdefault("by_player", {})["p1"] = 100
    (wd / "world.json").write_text(json.dumps(w), encoding="utf-8")
    run_tick(str(wd), "")
    retal = _events_of_type(wd, "RETALIATION_RESOLVE")[-1]
    tq = (_read(wd, "villages.json")["villages"][vid].get("train_queue") or [])
    assert tq and int(tq[0].get("start_tick") or 0) < int(retal["created_tick"])
    proj = _proj(wd)
    assert proj is not None
    assert proj.get("committed") is None
    finish = int(tq[0].get("complete_tick") or tq[0].get("ready_tick") or 0)
    _advance_to(wd, finish + 1)
    assert not (_read(wd, "villages.json")["villages"][vid].get("train_queue") or [])
    assert int((_read(wd, "villages.json")["villages"][vid].get("troops") or {}).get("militia") or 0) >= 5


def test_pre_warning_wall_not_committed(wd):
    (wd / "world.json").write_text(json.dumps(
        {"schema": "world_v0", "seed": "c831w", "tick": 0, "season": {"season_id": "S1", "end_tick": 9999}}),
        encoding="utf-8")
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "reg")
    run_tick(str(wd), "")
    vs = _read(wd, "villages.json")
    vid = sorted(vs["villages"].keys())[0]
    vs["villages"][vid]["resources"] = {"wood": 500, "clay": 500, "iron": 500, "food": 500}
    (wd / "villages.json").write_text(json.dumps(vs), encoding="utf-8")
    write_command(str(wd), "p1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "wall"}, "prewall")
    run_tick(str(wd), "")
    w = _read(wd, "world.json")
    w.setdefault("threat", {}).setdefault("by_player", {})["p1"] = 100
    (wd / "world.json").write_text(json.dumps(w), encoding="utf-8")
    run_tick(str(wd), "")
    retal = _events_of_type(wd, "RETALIATION_RESOLVE")[-1]
    bq = (_read(wd, "villages.json")["villages"][vid].get("build_queue") or [])
    ba = (_read(wd, "villages.json")["villages"][vid].get("build_active") or {})
    wall_job = ba if ba.get("active") else (bq[0] if bq else {})
    assert wall_job and int(wall_job.get("start_tick") or wall_job.get("started_tick") or 0) < int(retal["created_tick"])
    proj = _proj(wd)
    assert proj is not None
    assert proj.get("committed") is None


def test_post_warning_wall_committed_with_identity(wd):
    vid, retal = _boot(wd)
    rid = str(retal["id"])
    write_command(str(wd), "p1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "wall"}, "postwall")
    run_tick(str(wd), "")
    proj = _proj(wd)
    c = proj.get("committed") or {}
    assert c.get("kind") == "wall"
    assert c.get("retaliation_id") == rid
    assert int(c.get("accepted_tick") or 0) >= int(retal["created_tick"])
    assert c.get("command_id") == "postwall"
    assert c.get("village_id") == vid


def test_two_wall_jobs_picks_post_warning_job(wd):
    vid, retal = _boot(wd)
    created = int(retal["created_tick"])
    vs = _read(wd, "villages.json")
    v = vs["villages"][vid]
    v["build_queue"] = [{
        "building": "wall", "level_to": 1, "to_level": 1,
        "start_tick": created - 3, "finish_tick": created + 20,
        "tx_id": "oldwall", "job_id": "old_job",
    }]
    (wd / "villages.json").write_text(json.dumps(vs), encoding="utf-8")
    write_command(str(wd), "p1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "wall"}, "newwall")
    run_tick(str(wd), "")
    c = (_proj(wd) or {}).get("committed") or {}
    assert c.get("command_id") == "newwall"
    assert int(c.get("accepted_tick") or 0) >= created


def test_live_retaliation_pending_after_noise_appended_after_event(wd):
    _vid, retal = _boot(wd)
    rid = str(retal["id"])
    arrive = int(retal["execute_tick"])
    _append_scout_noise_after(wd)
    world = _simulate_lost_mirror(_read(wd, "world.json"))
    t = _tick(wd)
    auth = tr.load_pending(wd, world, t, reconcile=True)
    assert auth.get("p1", {}).get("retaliation_id") == rid
    assert int(auth["p1"]["arrive_tick"]) == arrive
    proj = tr.defense_projection(world, _read(wd, "villages.json"), "p1", t, workdir=wd)
    assert proj is not None
    assert proj.get("retaliation_id") == rid
    _advance_to(wd, arrive + 1)
    battles = list((wd / "reports").glob("battle_retal_*.json"))
    assert len(battles) == 1
    world2 = _read(wd, "world.json")
    auth2 = tr.load_pending(wd, world2, _tick(wd), reconcile=True)
    assert "p1" not in auth2


def test_cancelled_retaliation_stays_cancelled_after_noise_appended_after(wd):
    _vid, retal = _boot(wd)
    rid = str(retal["id"])
    world = _read(wd, "world.json")
    tr.load_pending(wd, world, _tick(wd), reconcile=True)
    cx = tr.cancel_retaliation(world, player_id="p1", tick=_tick(wd))
    assert cx["cancelled"]
    cancel_ev = {
        "schema": "event_v0",
        "id": "cancel_ev_c832",
        "execute_tick": _tick(wd),
        "type": "RETALIATION_CANCELLED",
        "payload": {**cx["record"], "defender_id": "p1", "player_id": "p1"},
    }
    with (wd / "events.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(cancel_ev) + "\n")
    _append_scout_noise_after(wd)
    world2 = _simulate_lost_mirror(_read(wd, "world.json"))
    auth = tr.load_pending(wd, world2, _tick(wd), reconcile=True)
    assert "p1" not in auth
    recon = tr.reconstruct_retaliation_state(tr._read_retaliation_events(wd), tick=_tick(wd))
    assert rid in recon["cancelled_ids"]
    assert rid not in (recon["pending"] or {})


def test_resolved_retaliation_does_not_resurrect_after_noise_appended_after(wd):
    _vid, retal = _boot(wd)
    rid = str(retal["id"])
    arrive = int(retal["execute_tick"])
    _advance_to(wd, arrive + 1)
    assert list((wd / "reports").glob("battle_retal_*.json"))
    _append_scout_noise_after(wd)
    world = _simulate_lost_mirror(_read(wd, "world.json"))
    auth = tr.load_pending(wd, world, _tick(wd), reconcile=True)
    assert "p1" not in auth
    proj = tr.defense_projection(world, _read(wd, "villages.json"), "p1", _tick(wd), workdir=wd)
    assert proj is None
    recon = tr.reconstruct_retaliation_state(tr._read_retaliation_events(wd), tick=_tick(wd))
    assert rid in recon["resolved_ids"]


def test_restart_recovery_matches_after_noise_appended_after(wd):
    _vid, retal = _boot(wd)
    rid = str(retal["id"])
    arrive = int(retal["execute_tick"])
    world_before = _read(wd, "world.json")
    tr.load_pending(wd, world_before, _tick(wd), reconcile=True)
    snap1 = dict((world_before.get("retaliation") or {}).get("pending") or {})
    _append_scout_noise_after(wd)
    world_after = _simulate_lost_mirror(_read(wd, "world.json"))
    tr.load_pending(wd, world_after, _tick(wd), reconcile=True)
    snap2 = dict((world_after.get("retaliation") or {}).get("pending") or {})
    assert snap1.get("p1", {}).get("retaliation_id") == rid
    assert snap2.get("p1", {}).get("retaliation_id") == rid
    assert int(snap1["p1"]["arrive_tick"]) == int(snap2["p1"]["arrive_tick"]) == arrive


def test_bounded_ui_evidence_tail_does_not_replace_authoritative_recovery(wd):
    _vid, retal = _boot(wd)
    p = wd / "events.jsonl"
    base_lines = p.read_text(encoding="utf-8").splitlines()
    noise = [
        json.dumps({
            "schema": "event_v0", "id": f"noise_{i}", "type": "SCOUT_REPORT",
            "execute_tick": 1, "payload": {"player_id": "p1"},
        })
        for i in range(4000)
    ]
    p.write_text("\n".join(base_lines + noise) + "\n", encoding="utf-8")
    assert len(tr._jsonl_tail_lines(p, 200)) <= 200
    world = _read(wd, "world.json")
    world = _simulate_lost_mirror(world)
    t = _tick(wd)
    auth = tr.load_pending(wd, world, t, reconcile=True)
    assert auth.get("p1", {}).get("retaliation_id") == str(retal["id"])
    tr._defense_ui_evidence_tail_reads = 0
    villages = _read(wd, "villages.json")
    out = tr.defense_projection(world, villages, "p1", t, workdir=wd)
    assert out is not None
    assert out.get("retaliation_id") == str(retal["id"])
    assert tr._defense_ui_evidence_tail_reads >= 1


def test_winner_defender_and_attacker_mapping(wd):
    from game.mvp.threat_retaliation_v1 import _find_retaliation_report

    rep_dir = wd / "reports"
    rep_dir.mkdir()
    for winner, expected in (("DEFENDER", "defender_win"), ("ATTACKER", "defender_loss")):
        rid = f"retal_test_{winner}"
        body = {
            "schema": "battle_report_v1", "event_id": rid, "winner": winner,
            "losses": {"defender": {"militia": 2}}, "loot": {"food": 5},
        }
        (rep_dir / f"battle_retal_p1_99_{winner}.json").write_text(json.dumps(body), encoding="utf-8")
        got = _find_retaliation_report(wd, "p1", rid, cancelled=False)
        assert got and got.get("outcome") == expected
        assert got.get("defender_losses") == {"militia": 2}
        assert got.get("loot_stolen") == {"food": 5}


def test_defense_get_readonly_and_stable(wd, monkeypatch):
    from tests._helpers.game_api_server import start_game_api_server

    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    _boot(wd, threat=100)
    world_before = (wd / "world.json").read_bytes()
    events_before = (wd / "events.jsonl").read_bytes() if (wd / "events.jsonl").exists() else b""
    with start_game_api_server(workdir=str(wd)) as (_h, port):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        bodies = []
        for _ in range(2):
            conn.request("GET", "/api/game/defense?player_id=p1")
            r = conn.getresponse()
            bodies.append(r.read())
        conn.close()
    assert (wd / "world.json").read_bytes() == world_before
    if events_before:
        assert (wd / "events.jsonl").read_bytes() == events_before
    assert bodies[0] == bodies[1]
    assert not list((wd / "reports").glob("battle_retal_*"))


def test_c8_i18n_committed_delta_defense_only():
    """Evaluate committed C8 i18n delta (f4ab777), not dirty worktree."""
    from tests._helpers.git_rev import git_rev_exists

    if not git_rev_exists("f4ab777", ROOT):
        pytest.skip("historical C8 commit unavailable in imported repo history")

    def _defense_keys(rev: str, lang: str) -> set:
        text = subprocess.check_output(
            ["git", "show", f"{rev}:aurion_web/i18n/{lang}.js"], cwd=ROOT,
        ).decode("utf-8")
        return {
            ln.split(":", 1)[0].strip().strip('"')
            for ln in text.splitlines()
            if '":' in ln and ln.strip().startswith('"defense.')
        }

    base = "f4ab777^"
    for lang in ("en", "cs"):
        parent = subprocess.check_output(
            ["git", "show", f"{base}:aurion_web/i18n/{lang}.js"], cwd=ROOT,
        ).decode("utf-8").splitlines()
        committed = subprocess.check_output(
            ["git", "show", f"f4ab777:aurion_web/i18n/{lang}.js"], cwd=ROOT,
        ).decode("utf-8").splitlines()
        pmap = {l.split(":", 1)[0].strip().strip('"'): l for l in parent if '":' in l and l.strip().startswith('"')}
        cmap = {l.split(":", 1)[0].strip().strip('"'): l for l in committed if '":' in l and l.strip().startswith('"')}
        added = set(cmap) - set(pmap)
        changed = {k for k in set(cmap) & set(pmap) if cmap[k] != pmap[k]}
        assert added, lang
        assert all(k.startswith("defense.") for k in added)
        assert not changed, sorted(changed)
    assert _defense_keys("f4ab777", "en") == _defense_keys("f4ab777", "cs")
