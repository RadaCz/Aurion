"""C8.1 defense-decision backend gate (no UI).

Drives the REAL command/event pipeline (write_command + run_tick) and the read-only defense endpoint,
asserting server-state truth for every C8.1 requirement:

  early Patrol cancel · late Patrol no-cancel · cancelled resolve no-op · mirror-loss recovery ·
  stale-cancellation rejection · duplicate-request idempotence · wall before/after ETA ·
  train before/after ETA · endpoint == queue/economy truth.

Run: python tools/c8_1_defense_gate_v1.py   ->  prints per-check lines + C8_1_DEFENSE_GATE_PASS/FAIL.
"""
from __future__ import annotations

import http.client
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aurion_core.canonical_json import canonical_dumps  # noqa: E402
from aurion_core.path_policy import guard_repo_write  # noqa: E402
from game.client_writer import write_command  # noqa: E402
from game.mvp.tick_runner import run_tick  # noqa: E402

_CHECKS: list[tuple[str, bool, str]] = []


def _check(name: str, ok: bool, detail: str = "") -> None:
    _CHECKS.append((name, bool(ok), detail))
    print(f"[C8.1] {'PASS' if ok else 'FAIL'} {name} {detail}".rstrip())


def _write_json(path: Path, obj: object) -> None:
    """The one JSON writer in this gate: repo-write-guarded + canonical bytes + exactly one newline."""
    guard_repo_write(Path(path))
    Path(path).write_text(canonical_dumps(obj) + "\n", encoding="utf-8")


def _read(wd: Path, name: str):
    p = wd / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _events(wd: Path, etype: str):
    p = wd / "events.jsonl"
    if not p.exists():
        return []
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines()
            if ln.strip() and json.loads(ln).get("type") == etype]


def _threat(wd: Path) -> int:
    w = _read(wd, "world.json") or {}
    return int(((w.get("threat") or {}).get("by_player") or {}).get("p1") or 0)


def _tick(wd: Path) -> int:
    return int((_read(wd, "world.json") or {}).get("tick") or 0)


def _boot(td: str, *, threat: int, food: int = 100):
    wd = Path(td)
    _write_json(wd / "world.json",
                {"schema": "world_v0", "seed": "c81_gate", "tick": 0, "season": {"season_id": "S1", "end_tick": 9999}})
    write_command(td, "p1", "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "reg")
    run_tick(td, "")
    vs = _read(wd, "villages.json")
    vid = sorted(vs["villages"].keys())[0]
    vs["villages"][vid].setdefault("resources", {})["food"] = int(food)
    _write_json(wd / "villages.json", vs)
    w = _read(wd, "world.json")
    w.setdefault("threat", {}).setdefault("by_player", {})["p1"] = int(threat)
    _write_json(wd / "world.json", w)
    run_tick(td, "")
    retal = _events(wd, "RETALIATION_RESOLVE")
    return vid, (retal[0] if retal else None)


def _patrol(td: str, vid: str, req: str) -> None:
    write_command(td, "p1", "PATROL", {"village_id": vid}, req)
    run_tick(td, "")


def _advance(td: str, target: int) -> None:
    wd = Path(td)
    while _tick(wd) < target:
        run_tick(td, "")


def _battle_reports(wd: Path):
    return sorted((wd / "reports").glob("battle_retal_*.json"))


def gate() -> bool:
    # 1) early cancel — threat 60 -> 45 (PATROL only), strike cancelled
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        vid, retal = _boot(td, threat=60)
        _patrol(td, vid, "p")
        _check("early_patrol_cancels", retal is not None and _threat(wd) == 45
               and len(_events(wd, "RETALIATION_CANCELLED")) == 1, f"threat={_threat(wd)}")

    # 2) late cancel — no cancel after the warning window
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        vid, retal = _boot(td, threat=60)
        _advance(td, int(retal["created_tick"]) + int(retal["payload"]["warning_ticks"]) + 1)
        _patrol(td, vid, "plate")
        _check("late_patrol_no_cancel", len(_events(wd, "RETALIATION_CANCELLED")) == 0,
               f"cancels={len(_events(wd, 'RETALIATION_CANCELLED'))}")

    # 3) cancelled resolve is a no-op (no battle)
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        vid, retal = _boot(td, threat=60)
        _patrol(td, vid, "p")
        _advance(td, int(retal["execute_tick"]) + 1)
        _check("cancelled_resolve_noop", not _battle_reports(wd), "no battle report")

    # 4) mirror-loss recovery — wipe world cancel mirror, cancel still holds from events
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        vid, retal = _boot(td, threat=60)
        _patrol(td, vid, "p")
        w = _read(wd, "world.json")
        w["retaliation"]["cancelled_retaliation_events"] = []
        w["retaliation"]["pending"] = {"p1": {"retaliation_id": retal["id"], "arrive_tick": int(retal["execute_tick"])}}
        _write_json(wd / "world.json", w)
        _advance(td, int(retal["execute_tick"]) + 1)
        _check("mirror_loss_recovery", not _battle_reports(wd)
               and retal["id"] in ((_read(wd, "world.json").get("retaliation") or {}).get("cancelled_retaliation_events") or []),
               "cancel survived lost mirror")

    # 5) stale-cancellation rejection — bogus mirror cancel with no event must NOT kill a live strike
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        vid, retal = _boot(td, threat=100)
        w = _read(wd, "world.json")
        w.setdefault("retaliation", {})["cancelled_retaliation_events"] = [retal["id"]]  # stale/bogus
        _write_json(wd / "world.json", w)
        _advance(td, int(retal["execute_tick"]) + 1)
        # the strike is NOT cancelled -> it lands -> a real battle report exists
        _check("stale_cancel_rejected", bool(_battle_reports(wd)), "live strike still resolved")

    # 6) duplicate-request idempotence — same request id charged once (threat + one PATROL_DONE)
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        vid, retal = _boot(td, threat=60)
        _patrol(td, vid, "same")
        _patrol(td, vid, "same")
        _check("duplicate_request_once", _threat(wd) == 45 and len(_events(wd, "PATROL_DONE")) == 1,
               f"threat={_threat(wd)} patrol_done={len(_events(wd, 'PATROL_DONE'))}")

    # 6b) distinct request id is a NEW legit patrol (threat reduced again; strike still cancelled once)
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        vid, retal = _boot(td, threat=60)
        _patrol(td, vid, "a")
        _patrol(td, vid, "b")
        _check("distinct_request_new_patrol",
               _threat(wd) == 30 and len(_events(wd, "PATROL_DONE")) == 2
               and len(_events(wd, "RETALIATION_CANCELLED")) == 1,
               f"threat={_threat(wd)} patrol_done={len(_events(wd, 'PATROL_DONE'))}")

    # 6c) insufficient food -> patrol is NOT available -> not recommended
    from game.mvp.threat_retaliation_v1 import defense_projection as _dp, load_pending as _lp
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        vid, retal = _boot(td, threat=60)
        # drop food below the 10-food patrol cost AFTER the scheduling tick (production would refill it)
        vs = _read(wd, "villages.json")
        vs["villages"][vid]["resources"]["food"] = 3
        _write_json(wd / "villages.json", vs)
        world = _read(wd, "world.json")
        villages = _read(wd, "villages.json")
        _lp(td, world, _tick(wd), reconcile=True)
        proj = _dp(world, villages, "p1", _tick(wd))
        _check("insufficient_food_no_patrol",
               proj is not None and proj["patrol"]["available"] is False
               and proj["recommended_action"] != "patrol",
               f"reco={proj['recommended_action'] if proj else None}")

    # 7) production wall before vs after ETA — shared battle uses the wall (defender losses 2 vs 3)
    def _wall_case(late: bool) -> int:
        with tempfile.TemporaryDirectory() as td:
            wd = Path(td)
            vid, retal = _boot(td, threat=100)
            write_command(td, "p1", "TRAIN", {"village_id": vid, "unit": "militia", "count": 3}, "tr")
            if late:
                run_tick(td, "")
                _advance(td, int(retal["execute_tick"]) - 1)
                write_command(td, "p1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "wall"}, "bw")
            else:
                write_command(td, "p1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "wall"}, "bw")
                run_tick(td, "")
            _advance(td, int(retal["execute_tick"]) + 1)
            rep = json.loads(_battle_reports(wd)[0].read_text(encoding="utf-8"))
            return int((rep["losses"]["defender"] or {}).get("militia") or 0)

    before_loss, after_loss = _wall_case(False), _wall_case(True)
    _check("wall_before_after_eta", before_loss == 2 and after_loss == 3,
           f"def_losses before={before_loss} after={after_loss}")

    # 8) train before vs after ETA — militia present/absent at the battle
    def _train_case(late: bool) -> dict:
        with tempfile.TemporaryDirectory() as td:
            wd = Path(td)
            vid, retal = _boot(td, threat=100)
            if late:
                _advance(td, int(retal["execute_tick"]) - 1)
                write_command(td, "p1", "TRAIN", {"village_id": vid, "unit": "militia", "count": 8}, "trl")
            else:
                write_command(td, "p1", "TRAIN", {"village_id": vid, "unit": "militia", "count": 8}, "tr")
                run_tick(td, "")
            _advance(td, int(retal["execute_tick"]) + 1)
            return json.loads(_battle_reports(wd)[0].read_text(encoding="utf-8"))

    tb, ta = _train_case(False), _train_case(True)
    _check("train_before_after_eta",
           tb["winner"] == "DEFENDER" and ta["winner"] == "ATTACKER"
           and int((tb["defender_present"] or {}).get("militia") or 0) > 0
           and int((ta["defender_present"] or {}).get("militia") or 0) == 0,
           f"before={tb['winner']} after={ta['winner']}")

    # 9) endpoint == queue/economy truth
    from tests._helpers.game_api_server import start_game_api_server
    from game.mvp.threat_retaliation_v1 import load_pending, defense_projection
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        vid, retal = _boot(td, threat=100)
        world = _read(wd, "world.json")
        villages = _read(wd, "villages.json")
        tick = int(world.get("tick") or 0)
        load_pending(td, world, tick, reconcile=True)
        truth = defense_projection(world, villages, "p1", tick)
        with start_game_api_server(workdir=td) as (_httpd, port):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/api/game/defense?player_id=p1")
            body = json.loads(conn.getresponse().read().decode("utf-8"))
            conn.close()
        ok = (body.get("retaliation_id") == truth["retaliation_id"]
              and body.get("recommended_action") == truth["recommended_action"]
              and body.get("wall", {}).get("cost") == truth["wall"]["cost"]
              and body.get("training", {}).get("cost") == truth["training"]["cost"]
              and body.get("training", {}).get("amount") == truth["training"]["amount"])
        _check("endpoint_equals_truth", ok, f"reco={body.get('recommended_action')}")

    # 10) endpoint auth — own player allowed, foreign forbidden (403), missing player id (400)
    from tests._helpers.game_api_server import start_game_api_server as _start2
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        _boot(td, threat=100)

        def _status(path: str) -> int:
            conn = http.client.HTTPConnection("127.0.0.1", port2, timeout=5)
            conn.request("GET", path)
            st = conn.getresponse().status
            conn.close()
            return st
        with _start2(workdir=td) as (_h2, port2):
            own = _status("/api/game/defense?player_id=p1")
            foreign = _status("/api/game/defense?player_id=ghost_intruder")
            missing = _status("/api/game/defense")
        _check("endpoint_auth", own == 200 and foreign == 403 and missing == 400,
               f"own={own} foreign={foreign} missing={missing}")

    # 11) cancellation feed exists (one item) with EN + CS catalog keys
    from game.mvp.status_cli import read_status_summary
    root = Path(__file__).resolve().parents[1]
    en = (root / "aurion_web" / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (root / "aurion_web" / "i18n" / "cs.js").read_text(encoding="utf-8")
    keys = ("reports.retaliationCancelledTitle", "reports.retaliationCancelledSummary")
    catalog_ok = all(f'"{k}"' in en and f'"{k}"' in cs for k in keys)
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        vid, retal = _boot(td, threat=60)
        _patrol(td, vid, "p")
        feed = read_status_summary(td, player_id="p1").get("player_feed") or []
        cancel_items = [it for it in feed if str(it.get("kind") or "") == "RETALIATION_CANCELLED"]
        _check("cancellation_feed_en_cs",
               catalog_ok and len(cancel_items) == 1
               and cancel_items[0].get("title_key") == "reports.retaliationCancelledTitle",
               f"items={len(cancel_items)} catalog={catalog_ok}")

    passed = all(ok for _n, ok, _d in _CHECKS)
    print("C8_1_DEFENSE_GATE_" + ("PASS" if passed else "FAIL"))
    return passed


if __name__ == "__main__":
    sys.exit(0 if gate() else 1)
