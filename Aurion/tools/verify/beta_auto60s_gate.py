from __future__ import annotations

import argparse
import http.client
import json
import os
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

from game.mvp.tick_runner import init_workdir, run_tick
from tools.funnel_metrics_v1 import write_funnel_metrics
from tools.postmortem_pack_v1 import write_postmortem


@dataclass(frozen=True)
class _Proc:
    name: str
    popen: subprocess.Popen


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _work_root_from_repo(repo_root: Path) -> Path:
    return (repo_root / ".." / "_aurion_work_root").resolve()


def _mkdir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _port_free(host: str, port: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _http_json(host: str, port: int, method: str, path: str, body: Optional[Dict[str, Any]], timeout_s: float) -> Tuple[int, Dict[str, Any]]:
    payload = b""
    headers = {"Accept": "application/json"}
    if body is not None:
        payload = json.dumps(body, separators=(",", ":"), sort_keys=True, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
        headers["Content-Length"] = str(len(payload))
    conn = http.client.HTTPConnection(host, port, timeout=timeout_s)
    try:
        conn.request(method, path, body=payload, headers=headers)
        resp = conn.getresponse()
        status = int(resp.status)
        raw = resp.read(2 * 1024 * 1024)
    finally:
        conn.close()
    try:
        obj = json.loads(raw.decode("utf-8")) if raw else {}
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        obj = {"_raw": raw[:200].decode("utf-8", errors="replace")}
    if not isinstance(obj, dict):
        obj = {"_non_dict": True}
    return status, obj


def _poll_health(host: str, port: int, deadline_s: float, per_try_timeout_s: float) -> Tuple[bool, str]:
    end = time.monotonic() + float(deadline_s)
    last = "no-attempt"
    while time.monotonic() < end:
        try:
            st, obj = _http_json(host, port, "GET", "/api/health", None, per_try_timeout_s)
        except (OSError, http.client.HTTPException) as e:
            last = f"{type(e).__name__}: {e}"
            continue
        if st == 200 and (obj.get("ok") is True or str(obj.get("status") or "").lower() == "ok"):
            return True, "ok"
        last = f"HTTP {st}"
    return False, last


def _start_game(repo_root: Path, game_work: Path, host: str, game_port: int) -> _Proc:
    logs = game_work.parent / "logs"
    _mkdir(logs)
    game_log = (logs / f"auto60_game_{game_port}.log").open("wb")
    game_err = (logs / f"auto60_game_{game_port}.err.log").open("wb")

    env = os.environ.copy()
    env["AURION_REQUIRE_TG_INITDATA"] = "0"
    env["AURION_DEV_ALLOW_NO_AUTH"] = "1"
    env["AURION_MODE"] = "dev"

    cmd = [
        sys.executable,
        "-m",
        "clients.game_api.service",
        "--workdir",
        str(game_work),
        "--host",
        host,
        "--port",
        str(game_port),
        "--web-root",
        str(repo_root / "clients" / "game_api" / "web_ui"),
    ]
    return _Proc("game", subprocess.Popen(cmd, cwd=str(repo_root), stdout=game_log, stderr=game_err, env=env))


def _terminate(p: _Proc) -> None:
    try:
        p.popen.terminate()
    except ProcessLookupError:
        return
    try:
        p.popen.wait(timeout=5.0)
    except subprocess.TimeoutExpired:
        try:
            p.popen.kill()
        except ProcessLookupError:
            pass


def _find_battle_report_with_replay(workdir: Path, player_id: str) -> Tuple[Optional[str], Optional[str]]:
    reports_dir = workdir / "reports"
    if not reports_dir.exists():
        return None, None
    # Deterministic scan.
    files = sorted(reports_dir.glob("battle_*.json"))
    for p in files:
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            continue
        if not isinstance(r, dict):
            continue
        # Keep it simple: any battle report counts (NPC demo), but require replay_ref.
        rr = r.get("replay_ref") if isinstance(r.get("replay_ref"), dict) else {}
        rpath = str((rr or {}).get("path") or "").strip()
        if rpath.startswith("replays/"):
            return str(p.name), rpath.split("/", 1)[1]
    return None, None


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Open Beta AUTO 60s gate: beta/start + onboarding/advance(AUTO) -> battle report + replay within 30 ticks.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--game-port", type=int, default=18098)
    ap.add_argument("--deadline-s", type=float, default=10.0)
    ap.add_argument("--per-try-timeout-s", type=float, default=0.35)
    ap.add_argument("--ticks", type=int, default=30)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(list(argv) if argv is not None else None)

    repo_root = _repo_root()
    work_root = _work_root_from_repo(repo_root)
    game_work = work_root / "beta_auto60" / "game_work"
    _mkdir(game_work)

    print("[AURION][BETA_AUTO60]")
    print(f"  game:   http://{args.host}:{args.game_port}/")
    print(f"  health: http://{args.host}:{args.game_port}/api/health")
    print(f"  ticks:  {int(args.ticks)}")

    if args.dry_run:
        return 0

    if not _port_free(args.host, int(args.game_port)):
        print(f"[AURION][BETA_AUTO60][FAIL] port in use: {args.host}:{args.game_port}", file=sys.stderr)
        return 3

    # Fresh deterministic workdir.
    init_workdir(str(game_work), seed=1, season_length_ticks=60)

    proc: Optional[_Proc] = None
    try:
        proc = _start_game(repo_root, game_work, args.host, int(args.game_port))

        ok_h, msg_h = _poll_health(args.host, int(args.game_port), float(args.deadline_s), float(args.per_try_timeout_s))
        if not ok_h:
            print(f"[AURION][BETA_AUTO60][FAIL] health: {msg_h}", file=sys.stderr)
            return 10

        st, obj = _http_json(args.host, int(args.game_port), "POST", "/api/game/beta/start", {"client": "web", "version": "auto60", "desired_name": None}, float(args.per_try_timeout_s))
        if st != 200 or obj.get("ok") is not True:
            print(f"[AURION][BETA_AUTO60][FAIL] beta/start status={st} obj={obj}", file=sys.stderr)
            return 11
        player_id = str(obj.get("player_id") or "").strip()
        if not player_id:
            print("[AURION][BETA_AUTO60][FAIL] missing player_id", file=sys.stderr)
            return 12

        # Ensure REGISTER is processed.
        contract = str(Path("game") / "contracts" / "game_contract_v0.json")
        run_tick(str(game_work), contract)

        # Advance deterministically until ATTACK is actually enqueued (troops must exist).
        saw_attack = False
        for _i in range(15):
            st2, obj2 = _http_json(args.host, int(args.game_port), "POST", "/api/game/onboarding/advance", {"player_id": player_id, "mode": "AUTO", "max_steps": 6}, float(args.per_try_timeout_s))
            if st2 != 200 or obj2.get("ok") is not True:
                print(f"[AURION][BETA_AUTO60][FAIL] onboarding/advance status={st2} obj={obj2}", file=sys.stderr)
                return 13
            applied = obj2.get("applied") if isinstance(obj2.get("applied"), list) else []
            if any(isinstance(a, dict) and a.get("cmd") == "ATTACK" for a in applied):
                saw_attack = True
                break
            run_tick(str(game_work), contract)
        if not saw_attack:
            print("[AURION][BETA_AUTO60][FAIL] AUTO did not enqueue ATTACK", file=sys.stderr)
            return 15

        # Simulate ~60s beta ticker (30 ticks @ 2s) deterministically.
        for _i in range(int(args.ticks)):
            run_tick(str(game_work), contract)

        rep, replay = _find_battle_report_with_replay(game_work, player_id)
        if not rep or not replay:
            print("[AURION][BETA_AUTO60][FAIL] missing battle report with replay", file=sys.stderr)
            return 14


        # Post-run deterministic artifacts for ops iteration.
        write_postmortem(str(game_work), run_kind="auto60")
        write_funnel_metrics(str(game_work))

        print(f"[AURION][BETA_AUTO60][OK] player={player_id} report={rep} replay={replay}")
        return 0
    finally:
        if proc is not None:
            _terminate(proc)


if __name__ == "__main__":
    raise SystemExit(main())
