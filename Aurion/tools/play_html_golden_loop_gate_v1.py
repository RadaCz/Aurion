#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Play.html golden-loop gate (Blok 640).

Boots the REAL single-origin stack (aurion_web/play.html + /api on ONE origin, via the local
reverse proxy) and drives the canonical player loop end-to-end through the SAME HTTP endpoints
play.html calls:

    open /play.html  ->  beta/start  ->  build farm  ->  train militia  ->  scout  ->  raid NPC  ->  reports

Each step is asserted against truth (farm built, militia credited, scout + battle reports appear,
the player feed is populated). The world is advanced DETERMINISTICALLY via run_tick between actions
(no real-time ticker), so the gate is fast and reproducible.

Outputs:
    reports/play_html_golden_loop_v1.json
    reports/play_html_golden_loop_v1.md
Verdict: PLAY_HTML_GOLDEN_LOOP_PASS / PLAY_HTML_GOLDEN_LOOP_FAIL
Exit code: 0 on PASS, 1 on FAIL.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "game" / "contracts" / "game_contract_v0.json"


def _http(method: str, url: str, *, body: Optional[dict] = None, headers: Optional[dict] = None,
          timeout: float = 6.0) -> tuple[int, Any]:
    data = None
    hdrs = dict(headers or {})
    if body is not None:
        data = json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")
        hdrs["content-type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except ValueError:
                return resp.status, raw
    except urllib.error.HTTPError as e:  # type: ignore[attr-defined]
        raw = e.read().decode("utf-8", errors="replace")
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw
    except (OSError, ValueError) as e:
        return 0, str(e)


def run_gate(*, workdir: Path, serve_port: int = 0, build_settle: int = 6,
             train_settle: int = 6, raid_settle: int = 6) -> dict[str, Any]:
    from game.mvp.tick_runner import init_workdir, run_tick
    from game.mvp.world_config import load_world_config, save_world_config
    from game.mvp.quests_v1 import building_level
    from tests._helpers.game_api_server import start_game_api_server
    from tools.local_reverse_proxy_v1 import ProxyHTTPServer, _make_handler
    import studio.http_api as smod

    steps: list[dict[str, Any]] = []

    def step(name: str, ok: bool, detail: str = "") -> bool:
        steps.append({"name": name, "ok": bool(ok), "detail": str(detail)})
        return bool(ok)

    gwd = workdir / "game_work"
    swd = workdir / "studio_work"
    for d in (gwd, swd):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    init_workdir(str(gwd), seed=1, season_length_ticks=1000)

    # Enable the PvE dungeon loop (demo-only; matches the live launcher).
    cfg = load_world_config(str(gwd))
    dng = cfg.get("dungeon") if isinstance(cfg.get("dungeon"), dict) else {}
    dng["run_enabled"] = True
    cfg["dungeon"] = dng
    save_world_config(str(gwd), cfg)

    def tick(n: int) -> None:
        for _ in range(int(n)):
            run_tick(str(gwd), contract_path=str(CONTRACT))

    studio_srv = None
    proxy = None
    try:
        # Studio backend (so /studio resolves on the single origin, like production).
        from http.server import HTTPServer
        studio_srv = HTTPServer(("127.0.0.1", 0), smod.Handler)
        studio_srv.workdir = str(swd)  # type: ignore[attr-defined]
        studio_srv.ui_root = os.path.join(os.path.dirname(smod.__file__), "ui")  # type: ignore[attr-defined]
        sport = int(studio_srv.server_address[1])
        threading.Thread(target=studio_srv.serve_forever, daemon=True).start()

        game_ui = str(ROOT / "clients" / "game_api" / "web_ui")
        with start_game_api_server(workdir=str(gwd), web_root=game_ui) as (gsrv, gport):
            handler = _make_handler(("127.0.0.1", gport), ("127.0.0.1", sport), ROOT / "aurion_web")
            proxy = ProxyHTTPServer(("127.0.0.1", serve_port), handler)
            port = int(proxy.server_address[1])
            threading.Thread(target=proxy.serve_forever, daemon=True).start()
            time.sleep(0.3)
            base = f"http://127.0.0.1:{port}"

            # --- 0) the canonical player client is served on this origin ---
            st, body = _http("GET", f"{base}/play.html")
            markers = isinstance(body, str) and ('data-tab="village"' in body) and ('id="view"' in body)
            step("play_html_served", st == 200 and markers, f"st={st} markers={markers}")

            # --- 1) beta/start -> guest + session ---
            st, beta = _http("POST", f"{base}/api/game/beta/start", body={})
            pid = str((beta or {}).get("player_id") or "") if isinstance(beta, dict) else ""
            tok = str((beta or {}).get("session_token") or "") if isinstance(beta, dict) else ""
            H = {"X-AURION-SESSION": tok} if tok else {}
            step("beta_start", st == 200 and bool(pid), f"st={st} player={pid}")
            if not pid:
                return _finish(steps)

            def status() -> dict:
                _s, s = _http("GET", f"{base}/api/game/status?player_id={pid}", headers=H)
                return s if isinstance(s, dict) else {}

            def crid(tag: str) -> str:
                return f"gate_{tag}_{int(time.time()*1000)%100000}"

            s0 = status()
            mine = next((z for z in (s0.get("villages_all") or [])
                         if isinstance(z, dict) and z.get("id") == s0.get("village_id")), {})
            npc = next((z for z in (s0.get("villages_all") or [])
                        if isinstance(z, dict) and str(z.get("owner_id") or "").startswith("npc")), {})
            mil0 = int((s0.get("troops") or {}).get("militia") or 0)

            # --- 2) build farm -> completes ---
            st, _ = _http("POST", f"{base}/api/game/quick/build?building=farm",
                          body={"player_id": pid, "client_request_id": crid("b")}, headers=H)
            step("build_accepted", st == 200, f"st={st}")
            tick(build_settle)
            buildings = ((status().get("village") or {}).get("buildings") or {})
            farm = int(building_level(buildings, "farm"))
            step("build_completed", farm >= 1, f"farm_level={farm}")

            # --- 3) train militia -> credited ---
            st, _ = _http("POST", f"{base}/api/game/quick/train?unit=militia&n=3",
                          body={"player_id": pid, "client_request_id": crid("t")}, headers=H)
            step("train_accepted", st == 200, f"st={st}")
            tick(train_settle)
            mil1 = int((status().get("troops") or {}).get("militia") or 0)
            step("train_credited", mil1 > mil0, f"militia {mil0} -> {mil1}")

            # --- 4) scout — the honest path (v709 fail-closed preflight) ---
            # 4a) with no scouts home the route must reject NOW, not one tick later in the feed.
            sx, sy = int(mine.get("x") or 0), int(mine.get("y") or 0)
            st, err = _http("POST", f"{base}/api/game/quick/scout",
                            body={"x": sx + 1, "y": sy, "player_id": pid, "client_request_id": crid("s0")}, headers=H)
            ecode = str((err or {}).get("error") or "") if isinstance(err, dict) else ""
            step("scout_fail_closed_no_scouts", st == 400 and ecode == "no_scouts", f"st={st} error={ecode}")
            # 4b) build barracks (scout training requires barracks lvl 1).
            st, _ = _http("POST", f"{base}/api/game/quick/build?building=barracks",
                          body={"player_id": pid, "client_request_id": crid("bb")}, headers=H)
            step("barracks_build_accepted", st == 200, f"st={st}")
            tick(build_settle)
            b_lvl = int(building_level(((status().get("village") or {}).get("buildings") or {}), "barracks"))
            step("barracks_completed", b_lvl >= 1, f"barracks_level={b_lvl}")
            # 4c) train scouts, then the scout command is accepted for real.
            st, _ = _http("POST", f"{base}/api/game/quick/train?unit=scout&n=2",
                          body={"player_id": pid, "client_request_id": crid("ts")}, headers=H)
            step("scout_train_accepted", st == 200, f"st={st}")
            tick(train_settle)
            st, _ = _http("POST", f"{base}/api/game/quick/scout",
                          body={"x": sx + 1, "y": sy, "player_id": pid, "client_request_id": crid("s")}, headers=H)
            step("scout_accepted", st == 200, f"st={st} to=({sx+1},{sy})")
            tick(3)

            # --- 5) raid an NPC -> battle report ---
            raided = False
            if npc:
                st, _ = _http("POST", f"{base}/api/game/quick/raid",
                              body={"x": int(npc.get("x")), "y": int(npc.get("y")),
                                    "player_id": pid, "client_request_id": crid("r")}, headers=H)
                raided = (st == 200)
                step("raid_accepted", raided, f"st={st} npc=({npc.get('x')},{npc.get('y')})")
                tick(raid_settle)
            else:
                step("raid_accepted", False, "no npc village in status.villages_all")

            # --- 6) reports / player feed populated ---
            _s, recent = _http("GET", f"{base}/api/game/reports/recent?limit=20&player_id={pid}", headers=H)
            items = (recent or {}).get("items") if isinstance(recent, dict) else None
            _s2, lar = _http("GET", f"{base}/api/game/last_action_report?player_id={pid}", headers=H)
            has_lar = isinstance(lar, dict) and bool(lar.get("summary") or lar.get("action_type"))
            has_reports = bool(items) or has_lar
            step("reports_present", has_reports,
                 f"recent={len(items) if isinstance(items, list) else 0} last_action={has_lar}")

            # --- 6b) the truthful completion feed shows what actually finished (Blok 641) ---
            feed = status().get("player_feed") or []
            kinds = {str(it.get("kind") or "") for it in feed if isinstance(it, dict)}
            step("player_feed_completions", "BUILD_FINISHED" in kinds and "TRAIN_FINISHED" in kinds,
                 f"feed={len(feed)} kinds={sorted(kinds)}")

            # --- 6c) the server player_flow drives the loop (v645/v646) ---
            st_final = status()
            pf = st_final.get("player_flow") if isinstance(st_final.get("player_flow"), dict) else {}
            step("player_flow_present", pf.get("schema") == "player_flow_v1" and bool(pf.get("current_goal")),
                 f"phase={pf.get('phase')} goal={(pf.get('current_goal') or {}).get('id')}")
            pf_kinds = {str(it.get("kind") or "") for it in (pf.get("latest_results") or []) if isinstance(it, dict)}
            step("player_flow_results_has_train", "TRAIN_FINISHED" in pf_kinds, f"latest={sorted(pf_kinds)}")
            cur_mil = int((st_final.get("troops") or {}).get("militia") or 0)
            act_ids = {str(a.get("id") or "") for a in (pf.get("available_actions") or [])}
            # When the army is raid-ready, the server must recommend a raid action.
            step("player_flow_recommends_raid", (cur_mil < 5) or any("raid" in a for a in act_ids),
                 f"militia={cur_mil} actions={sorted(act_ids)}")
            # The endpoint returns the same contract.
            _se, pf_ep = _http("GET", f"{base}/api/game/player_flow?player_id={pid}", headers=H)
            step("player_flow_endpoint", isinstance(pf_ep, dict) and pf_ep.get("schema") == "player_flow_v1",
                 f"st={_se}")

            return _finish(steps)
    finally:
        try:
            if proxy is not None:
                proxy.shutdown(); proxy.server_close()
        except OSError:
            pass
        try:
            if studio_srv is not None:
                studio_srv.shutdown(); studio_srv.server_close()
        except OSError:
            pass


def _finish(steps: list[dict[str, Any]]) -> dict[str, Any]:
    ok = all(s["ok"] for s in steps)
    return {
        "schema": "play_html_golden_loop_v1",
        "ok": ok,
        "verdict": "PLAY_HTML_GOLDEN_LOOP_PASS" if ok else "PLAY_HTML_GOLDEN_LOOP_FAIL",
        "steps": steps,
        "failed_steps": [s["name"] for s in steps if not s["ok"]],
    }


def _write_reports(doc: dict[str, Any]) -> None:
    reports = ROOT / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "play_html_golden_loop_v1.json").write_text(
        json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    lines = [f"# Play.html Golden Loop — {doc['verdict']}", ""]
    for s in doc["steps"]:
        lines.append(f"- [{'PASS' if s['ok'] else 'FAIL'}] **{s['name']}** — {s['detail']}")
    (reports / "play_html_golden_loop_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    from aurion_core.path_policy import guard_repo_write  # same guard serve_and_smoke uses
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None, help="stack workdir (default: ../_aurion_work_root/play_html_golden_loop)")
    ap.add_argument("--serve-port", type=int, default=0, help="single-origin port (0 = auto)")
    args = ap.parse_args(argv)

    wd = Path(args.workdir) if args.workdir else (ROOT.parent / "_aurion_work_root" / "play_html_golden_loop")
    wd = guard_repo_write(wd.resolve())
    doc = run_gate(workdir=wd, serve_port=int(args.serve_port))
    _write_reports(doc)
    print(f"[PLAY_HTML_GOLDEN_LOOP] {doc['verdict']}")
    for s in doc["steps"]:
        print(f"  [{'PASS' if s['ok'] else 'FAIL'}] {s['name']} — {s['detail']}")
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
