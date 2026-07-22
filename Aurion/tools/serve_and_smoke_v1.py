"""Serve the single-domain stack on a fixed local port and smoke an EXTERNAL base URL.

For tunnel-based staging (ngrok / cloudflared) when there is no VPS yet:

    # terminal 1:
    ngrok http 8088        # -> https://<sub>.ngrok-free.dev -> http://localhost:8088
    # terminal 2:
    python -m tools.serve_and_smoke_v1 --serve-port 8088 --base https://<sub>.ngrok-free.dev

Boots Game + Studio + the reverse proxy (PUBLIC MODE, real aurion_web portal) on
127.0.0.1:<serve-port>, then runs smoke_v2 against --base — a REAL public HTTPS
URL with a valid (tunnel) cert. This is the genuine public-internet proof of the
single-domain organism, no VPS required. --hold keeps serving after the smoke so
you can open the public URL in a browser.

Verdict comes from smoke_v2: AURION_ONLINE_TRUTH_PASS / _FAIL.

Shared-origin note: the --base origin (tunnel/LAN URL) is auto-added to the write
guard allowlist (AURION_WEB_CORS_ORIGINS) so remote testers do not hit 403
bad_origin on commands / quest claims. To pin origins yourself, set
AURION_WEB_CORS_ORIGINS before launch and it wins (no wildcard is ever opened).
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import sys
import threading
import time
from http.server import HTTPServer
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.path_policy import guard_repo_write
from clients.game_api.web_cors_v1 import compute_web_cors_origins
from tools.net_bind_v1 import REUSE_ADDRESS, bind_socket_exclusively


def configure_public_cors(base: str, serve_port: int,
                          env: Optional[dict] = None) -> list:
    """Wire the shared/public session origin into the write-guard allowlist.

    Testers on LAN/tunnel send the PUBLIC origin (the --base URL), which the
    default localhost-only allowlist rejects with 403 bad_origin. Derive the
    allowlist from base + serve_port so shared links can actually play. An
    explicit operator override of AURION_WEB_CORS_ORIGINS always wins.
    """
    env = os.environ if env is None else env
    if str(env.get("AURION_WEB_CORS_ORIGINS", "")).strip():
        return [o for o in env["AURION_WEB_CORS_ORIGINS"].split(",") if o.strip()]
    origins = compute_web_cors_origins(base=base, serve_port=int(serve_port))
    env["AURION_WEB_CORS_ORIGINS"] = ",".join(origins)
    return origins


class _Reuse(HTTPServer):
    allow_reuse_address = REUSE_ADDRESS

    def server_bind(self):
        bind_socket_exclusively(self.socket)
        HTTPServer.server_bind(self)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        # NEVER os.kill(pid, 0) here: on Windows any sig other than the two
        # CTRL events calls TerminateProcess — the "liveness probe" would
        # MURDER the running stack (caught live while proving this guard).
        import ctypes
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            ok = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
            STILL_ACTIVE = 259
            return bool(ok) and code.value == STILL_ACTIVE
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def acquire_stack_lock(workdir: Path) -> Path:
    """Cross-process single-instance guard for one game workdir (CONTRACT-20).

    Playtester iter-5 finding FF1 (systemic): TWO serve_and_smoke stacks —
    spawned ~1 s apart, the launcher's port-health check raced — ran their
    own TICKERS over the SAME workdir. The per-process RLock cannot see the
    other process, so the two tick loops alternately clobbered each other's
    persists: dungeon keys flip-flopped 1->0->2->0, a started research
    evaporated (R1), the HUD showed a false "world stalled" banner, and
    latency spiked. One workdir = one stack: the lockfile holds the owning
    PID; a second start REFUSES with an honest message; a stale lock (dead
    PID, e.g. after a hard kill) is replaced silently.
    """
    workdir.mkdir(parents=True, exist_ok=True)
    lock = workdir / ".stack.lock"
    for _attempt in range(3):
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode("ascii"))
            os.close(fd)
            import atexit

            def _release(p=lock):
                try:
                    if p.is_file() and p.read_text(encoding="ascii").strip() == str(os.getpid()):
                        p.unlink()
                except OSError:
                    pass
            atexit.register(_release)
            return lock
        except FileExistsError:
            try:
                other = int((lock.read_text(encoding="ascii").strip() or "0"))
            except (OSError, ValueError):
                other = 0
            if _pid_alive(other):
                raise SystemExit(
                    f"[serve_and_smoke] REFUSING to start: another stack (pid {other}) "
                    f"already owns {workdir} — two tickers on one world corrupt it "
                    f"(iter-5 FF1). Run AURION.cmd stop first."
                ) from None
            try:
                lock.unlink()
            except OSError:
                pass
    raise SystemExit(f"[serve_and_smoke] could not acquire stack lock at {lock}")


def prepare_workdirs(workdir: Path) -> tuple[Path, Path, bool]:
    """Prepare game_work + studio_work under `workdir`. Returns (gwd, swd, reused).

    CONTRACT-11b (2026-07-17, playtester iter-3 finding S2): this tool
    started life as an ephemeral smoke harness and wiped BOTH workdirs on
    every start — but AURION.cmd play made it the product launcher, so
    every restart erased the player's world (tick back to 1, villages
    gone; restarts are routine because of stack degradation). A Travian
    world is persistent by contract ("funguje na fresh i rozehraném
    světě"). The game world is REUSED when it exists and looks valid
    (world.json present); set AURION_FRESH_WORLD=1 (or pass --fresh) for
    the old wipe. studio_work stays ephemeral (smoke-only surface).
    """
    from game.mvp.tick_runner import init_workdir

    gwd, swd = workdir / "game_work", workdir / "studio_work"
    fresh_env = str(os.environ.get("AURION_FRESH_WORLD") or "").strip() == "1"
    # A kill can land inside the atomic world.json tmp+replace window (the
    # degraded stack makes that window long), leaving a played world whose
    # world.json is momentarily absent — checking world.json alone would
    # then silently erase the player's villages. ANY world artifact marks
    # the dir as a played world; never wipe it unless --fresh asked.
    _artifacts = ("world.json", "world.json.tmp", "villages.json", "players.json")
    reuse_game = (not fresh_env) and any((gwd / a).is_file() for a in _artifacts)
    if reuse_game and not (gwd / "world.json").is_file():
        tmp = gwd / "world.json.tmp"
        if tmp.is_file():
            tmp.replace(gwd / "world.json")  # finish the interrupted atomic write
    for d in (gwd, swd):
        if d == gwd and reuse_game:
            continue
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    if not reuse_game:
        init_workdir(str(gwd), seed=1, season_length_ticks=1000)
    return gwd, swd, reuse_game


def run(*, serve_port: int, base: str, ops_key: Optional[str], workdir: Path,
        report_path: Path, hold: bool = False, insecure: bool = False,
        ticker: bool = False, ticker_interval: float = 4.0,
        bind: str = "127.0.0.1") -> dict[str, Any]:
    from game.mvp.tick_runner import init_workdir, run_tick
    from game.mvp.world_config import load_world_config, save_world_config
    from tests._helpers.game_api_server import start_game_api_server
    from tools.aurion_online_smoke_v2 import run_smoke
    from tools.local_reverse_proxy_v1 import ProxyHTTPServer, _make_handler
    import studio.http_api as smod

    key = ops_key or secrets.token_hex(32)
    acquire_stack_lock(workdir)
    gwd, swd, reused = prepare_workdirs(workdir)
    print(f"[serve_and_smoke] game_work: {'REUSED existing world' if reused else 'fresh init'} at {gwd}")

    # Live-demo world config: enable the PvE dungeon raid loop so players can
    # raid the dungeon POIs surfaced on the map (gate defaults off for golden
    # baseline stability; this is a demo-only override, not a golden change).
    _cfg = load_world_config(str(gwd))
    _dng = _cfg.get("dungeon") if isinstance(_cfg.get("dungeon"), dict) else {}
    _dng["run_enabled"] = True
    # P10 step 5 (2026-07-20): the transplanted hero model goes live in the
    # PLAYED world only (same pattern as run_enabled; baseline + goldens stay
    # untouched). Command capacity grows with hero level, tier 2+ gates behind
    # hero level or equipment, rooms feed hero XP.
    _dng["hero_model_enabled"] = True
    _cfg["dungeon"] = _dng
    # Article 7 accessibility (2026-07-20): the key economy goes live in the
    # played world. Entering a dungeon consumes key/dungeon_t{tier} exactly once
    # per run (dungeon_raid._consume_dungeon_key -> keys_spent_total), which is
    # what the t2_spend_dungeon_key quest counts. Without this flag keys are
    # never burned and the quest is unsatisfiable.
    _pve = _cfg.get("pve") if isinstance(_cfg.get("pve"), dict) else {}
    _pve["require_dungeon_key"] = True
    _cfg["pve"] = _pve
    save_world_config(str(gwd), _cfg)
    # The onboarding reward machine (ux_rewards_v1) is the designed t1-key
    # source — step_first_expedition mints {bp/unit_spear_t1, key/dungeon_t1}
    # exactly once (depth_loop_causal_gate pins it). Until now only that gate's
    # synthetic world ever wrote ux_config.json, so the brain never ran where a
    # player actually plays. Profile-only, reversible; baseline worlds have no
    # ux_config.json and goldens stay byte-identical.
    (gwd / "ux_config.json").write_text(json.dumps({
        "schema": "ux_config_v1",
        "enable": {"onboarding_objectives": True, "quest_rewards": True},
    }, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    # Fun Sprint demo slice: first-blood + VS1 UI gating (does not touch golden baseline init).
    from tools.enable_vertical_slice_v1 import enable_vs1
    enable_vs1(str(gwd))

    # Hardened public posture: public mode on, and BOTH ops + admin secrets set so the
    # ops/admin/destructive surface is gated (see tools.public_surface_exposure_gate_v1).
    saved = {k: os.environ.get(k) for k in ("AURION_PUBLIC_MODE", "AURION_OPS_API_KEY", "AURION_ADMIN_TOKEN")}
    os.environ["AURION_PUBLIC_MODE"] = "1"
    os.environ["AURION_OPS_API_KEY"] = key
    os.environ.setdefault("AURION_ADMIN_TOKEN", secrets.token_hex(32))
    # Let the shared/public origin (LAN IP or tunnel URL) reach the write guard,
    # otherwise every remote tester hits 403 bad_origin on commands/quest claims.
    configure_public_cors(str(base), int(serve_port))

    studio_httpd = _Reuse(("127.0.0.1", 0), smod.Handler)
    studio_httpd.workdir = str(swd)  # type: ignore[attr-defined]
    studio_httpd.ui_root = os.path.join(os.path.dirname(smod.__file__), "ui")  # type: ignore[attr-defined]
    sport = int(studio_httpd.server_address[1])
    threading.Thread(target=studio_httpd.serve_forever, daemon=True).start()
    game_ui = str(ROOT / "clients" / "game_api" / "web_ui")
    try:
        with start_game_api_server(workdir=str(gwd), web_root=game_ui) as (gsrv, gport):
            try:  # deepen the game accept backlog for browser asset bursts
                gsrv.socket.listen(256)
            except OSError:
                pass
            # Backends (game/studio) always stay on loopback; only the PUBLIC proxy honors --bind
            # so a LAN/public beta can expose play.html on 0.0.0.0 while internals stay private.
            handler = _make_handler(("127.0.0.1", gport), ("127.0.0.1", sport), ROOT / "aurion_web")
            proxy = ProxyHTTPServer((bind, serve_port), handler)
            threading.Thread(target=proxy.serve_forever, daemon=True).start()
            if ticker:
                # In-process world ticker: passive resource growth + build/train completion.
                # Single ticking source (server only intakes commands), in the same process,
                # so it shares the per-workdir lock — no cross-process write race.
                _contract = ROOT / "game" / "contracts" / "game_contract_v0.json"
                def _tick_loop():
                    # Ops daemon: a single bad tick must NEVER kill the ticker (which would
                    # silently freeze the whole world). Catch everything, log it, keep ticking.
                    import traceback as _tb
                    import json as _json
                    _errlog = gwd / "ops" / "ticker_errors.log"
                    _hb = gwd / "ops" / "ticker_heartbeat.json"
                    def _beat(err=None):
                        # Ops heartbeat (wall-clock is allowed in the ORCHESTRATION layer, never in game truth).
                        try:
                            _wt = 0
                            _wf = gwd / "world.json"
                            if _wf.exists():
                                _wt = int((_json.loads(_wf.read_text(encoding="utf-8")) or {}).get("tick") or 0)
                            _hb.parent.mkdir(parents=True, exist_ok=True)
                            _hb.write_text(_json.dumps({"schema": "ticker_heartbeat_v1", "tick": _wt,
                                                        "wall_ts": time.time(), "interval": float(ticker_interval),
                                                        "last_error": (str(err)[:200] if err else None)}, sort_keys=True, ensure_ascii=False), encoding="utf-8")
                        except OSError:
                            pass
                    while True:
                        try:
                            run_tick(str(gwd), contract_path=str(_contract))
                            _beat()
                        except BaseException as e:  # noqa: BLE001 — daemon resilience by design
                            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                                raise
                            try:
                                _errlog.parent.mkdir(parents=True, exist_ok=True)
                                with _errlog.open("a", encoding="utf-8") as _f:
                                    _f.write(f"{type(e).__name__}: {e}\n{_tb.format_exc()}\n")
                            except OSError:
                                pass
                            _beat(f"{type(e).__name__}: {e}")
                        time.sleep(max(0.5, float(ticker_interval)))
                threading.Thread(target=_tick_loop, daemon=True).start()
                print(f"world ticker: every {ticker_interval}s (in-process)", flush=True)
            print(f"serving single-domain stack on http://{bind}:{serve_port}  "
                  f"(game={gport} studio={sport} public_mode=1)", flush=True)
            print(f"smoking public base: {base}", flush=True)
            time.sleep(0.5)
            try:
                doc = run_smoke(base=base, ops_key=key, report_path=report_path, insecure=insecure)
                if hold:
                    print(f"\nholding open: {base}  (Ctrl+C to stop)", flush=True)
                    try:
                        while True:
                            time.sleep(3600)
                    except KeyboardInterrupt:
                        pass
                return doc
            finally:
                proxy.shutdown()
                proxy.server_close()
    finally:
        studio_httpd.shutdown()
        studio_httpd.server_close()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--serve-port", type=int, default=8088, help="local port the tunnel forwards to")
    p.add_argument("--base", required=True, help="public base URL (e.g. https://<sub>.ngrok-free.dev)")
    p.add_argument("--ops-key", default=None, help="ops key (random if omitted)")
    p.add_argument("--hold", action="store_true", help="keep serving after the smoke")
    p.add_argument("--insecure", action="store_true", help="skip TLS verify (self-signed tunnels only)")
    p.add_argument("--ticker", action="store_true", help="run an in-process world ticker (passive resource growth + build completion)")
    p.add_argument("--ticker-interval", type=float, default=4.0, help="seconds between world ticks (with --ticker)")
    p.add_argument("--bind", default="127.0.0.1", help="host the PUBLIC proxy binds to (use 0.0.0.0 for LAN/public beta; backends stay loopback)")
    p.add_argument("--fresh", action="store_true",
                   help="wipe the game world before serving (default: reuse an existing valid world — CONTRACT-11b)")
    p.add_argument("--report", default=str(ROOT / "reports" / "aurion_online_smoke_tunnel.json"))
    a = p.parse_args()
    if a.fresh:
        os.environ["AURION_FRESH_WORLD"] = "1"
    out = run(
        serve_port=a.serve_port, base=a.base, ops_key=a.ops_key, hold=a.hold, insecure=a.insecure,
        ticker=a.ticker, ticker_interval=a.ticker_interval, bind=a.bind,
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "serve_and_smoke").resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if out["ok"] else 1)
