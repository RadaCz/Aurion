#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""60-minute autoplayer (v659) — proves the first hour has content and never freezes.

An ideal client: each step it reads the SERVER player_flow, executes the recommended action verbatim
(no client heuristics), advances the world deterministically, and measures the loop. If player_flow
ever leaves an existing player with no enabled action, that is an anti-idle FREEZE and fails the gate.

Metrics: time_to_first_{build,train,scout,raid}, raid_count, command_rejections, feed_results_count,
quests_advanced, idle_steps. Verdict: PLAYER_60MIN_LOOP_PASS / _FAIL.
Outputs: reports/player_60min_autoplayer_v1.json / .md ; exit 0 on PASS.
"""

from __future__ import annotations

import argparse
import json
import shutil
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Optional

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "game" / "contracts" / "game_contract_v0.json"


def _http(method: str, url: str, *, body: Optional[dict] = None, headers: Optional[dict] = None) -> tuple[int, Any]:
    data = json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8") if body is not None else None
    hdrs = dict(headers or {})
    if data is not None:
        hdrs["content-type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except ValueError:
                return resp.status, raw
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw
    except (OSError, ValueError) as e:
        return 0, str(e)


def run_autoplayer(
    *,
    workdir: Path,
    max_steps: int = 120,
    settle: int = 2,
    on_step: Optional[Callable[[Dict[str, Any], Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    from game.mvp.tick_runner import init_workdir, run_tick
    from game.mvp.world_config import load_world_config, save_world_config
    from tests._helpers.game_api_server import start_game_api_server

    gwd = workdir / "game_work"
    if gwd.exists():
        shutil.rmtree(gwd)
    gwd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(gwd), seed=1, season_length_ticks=1000)
    cfg = load_world_config(str(gwd))
    dng = cfg.get("dungeon") if isinstance(cfg.get("dungeon"), dict) else {}
    dng["run_enabled"] = True
    # P10 (2026-07-20): the autoplayer simulates the PLAYED world, whose
    # profile (serve_and_smoke) runs the transplanted hero model — without it
    # the calibrated boss is unbeatable at L1 and the corridor cannot finish.
    dng["hero_model_enabled"] = True
    cfg["dungeon"] = dng
    # Article 7 accessibility (2026-07-20), mirroring the played profile
    # (serve_and_smoke): dungeon entry burns key/dungeon_t{tier} exactly once
    # (-> keys_spent_total, the store t2_spend_dungeon_key counts) ...
    pve = cfg.get("pve") if isinstance(cfg.get("pve"), dict) else {}
    pve["require_dungeon_key"] = True
    cfg["pve"] = pve
    save_world_config(str(gwd), cfg)
    # ... and the onboarding reward machine mints the t1 key on the first
    # expedition (ux_rewards_v1 step_first_expedition, exactly-once).
    (gwd / "ux_config.json").write_text(json.dumps({
        "schema": "ux_config_v1",
        "enable": {"onboarding_objectives": True, "quest_rewards": True},
    }, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

    def tick(n: int) -> None:
        for _ in range(int(n)):
            run_tick(str(gwd), contract_path=str(CONTRACT))

    m: Dict[str, Any] = {
        "time_to_first_build": None, "time_to_first_train": None,
        "time_to_first_scout": None, "time_to_first_raid": None,
        "raid_count": 0, "command_rejections": 0, "feed_results_count": 0,
        "quests_advanced": 0, "idle_steps": 0, "steps": 0, "actions_executed": 0,
        "rewards_claimed": 0, "time_to_first_claim": None,
        "tiles_claimed": 0, "time_to_first_tile": None,
        "market_actions": 0, "dungeon_actions": 0, "salvage_actions": 0, "craft_actions": 0,
    }
    notes: list[str] = []

    with start_game_api_server(workdir=str(gwd)) as (_srv, port):
        base = f"http://127.0.0.1:{port}"
        st, beta = _http("POST", f"{base}/api/game/beta/start", body={})
        pid = str((beta or {}).get("player_id") or "") if isinstance(beta, dict) else ""
        tok = str((beta or {}).get("session_token") or "") if isinstance(beta, dict) else ""
        H = {"X-AURION-SESSION": tok} if tok else {}
        if not pid:
            return _finish(m, notes, ok=False, reason=f"beta_start failed st={st}")

        def crid(tag: str) -> str:
            return f"auto_{tag}_{m['actions_executed']}"

        seen_reject = set()
        last_quest = None
        for step in range(int(max_steps)):
            m["steps"] = step + 1
            _s, status = _http("GET", f"{base}/api/game/status?player_id={pid}", headers=H)
            status = status if isinstance(status, dict) else {}
            pf = status.get("player_flow") if isinstance(status.get("player_flow"), dict) else {}
            cur_tick = int(status.get("tick") or 0)

            # metrics from observed state
            m["feed_results_count"] = max(m["feed_results_count"], len(status.get("player_feed") or []))
            lr = status.get("last_rejected") if isinstance(status.get("last_rejected"), dict) else None
            if lr and lr.get("id") and lr["id"] not in seen_reject:
                seen_reject.add(lr["id"]); m["command_rejections"] += 1
            qr = status.get("quest_rail") if isinstance(status.get("quest_rail"), dict) else {}
            if qr.get("active_id") and qr.get("active_id") != last_quest:
                if last_quest is not None:
                    m["quests_advanced"] += 1
                last_quest = qr.get("active_id")

            actions = pf.get("available_actions") if isinstance(pf.get("available_actions"), list) else []
            primary = next(
                (a for a in actions if isinstance(a, dict) and a.get("enabled") is not False and a.get("api")
                 and (a.get("primary") or a.get("recommended"))),
                None,
            )
            if not primary:
                primary = next((a for a in actions if isinstance(a, dict) and a.get("enabled") is not False and a.get("api")), None)

            # Anti-idle: an existing player in a ready world must always have an enabled action.
            if not primary:
                m["idle_steps"] += 1
                tick(1)
                continue

            # Don't spam: if the recommended action is build/train but that queue is busy, wait a tick.
            q = status.get("queues") if isinstance(status.get("queues"), dict) else {}
            aid = str(primary.get("id") or "")
            if aid.startswith("build_") and (q.get("build") or []):
                tick(1); continue
            if aid.startswith("train_") and (q.get("train") or []):
                tick(1); continue
            # An ideal client doesn't fire a build it can't afford (that would be a rejected command).
            # If the recommended build is unaffordable, wait a tick to accumulate resources instead.
            if aid.startswith("build_"):
                _bld = str((primary.get("query") or {}).get("building") or "")
                if _bld:
                    try:
                        from game.mvp.economy_costs import build_cost
                        _cost = build_cost(_bld, 1)
                        _res = pf.get("resources") if isinstance(pf.get("resources"), dict) else {}
                        if any(int(_res.get(k) or 0) < int(_cost.get(k) or 0) for k in _cost):
                            tick(1); continue
                    except (ImportError, OSError, ValueError, TypeError, KeyError):
                        pass

            # Execute the server-recommended action verbatim.
            qy = primary.get("query") or {}
            qs = "&".join(f"{k}={v}" for k, v in qy.items())
            url = base + str(primary.get("api")) + (("?" + qs) if qs else "")
            payload = dict(primary.get("payload") or {})
            payload["player_id"] = pid
            payload["client_request_id"] = crid(aid[:6])
            _hs, _ = _http("POST", url, body=payload, headers=H)
            m["actions_executed"] += 1

            kind = ("claim" if aid == "claim_reward" else "tile" if aid == "claim_tile"
                    else "market" if aid.startswith("market_") else "dungeon" if aid == "dungeon_enter"
                    else "salvage" if aid == "salvage_item" else "craft" if aid == "craft_shards"
                    else "build" if aid.startswith("build_")
                    else "train" if aid.startswith("train_")
                    else "scout" if ("scout" in aid) else "raid" if ("raid" in aid) else "other")
            key = f"time_to_first_{kind}"
            if key in m and m[key] is None:
                m[key] = cur_tick
            if kind == "tile":
                m["tiles_claimed"] += 1
            if kind == "raid":
                m["raid_count"] += 1
                # A real client surfaces the battle result -> reports/recent, which credits the NPC win
                # (npc_tier1_wins -> quest reward + camp cooldown). Without this the camp never goes on
                # cooldown and the ideal client would farm it forever. Crediting is idempotent.
                tick(settle)
                _http("GET", f"{base}/api/game/reports/recent?limit=10", headers=H)
            elif kind == "scout":
                for _wait in range(12):
                    tick(2)
                    _ws, st_w = _http("GET", f"{base}/api/game/status?player_id={pid}", headers=H)
                    st_w = st_w if isinstance(st_w, dict) else {}
                    deck_w = st_w.get("target_deck") if isinstance(st_w.get("target_deck"), list) else []
                    top_w = deck_w[0] if deck_w and isinstance(deck_w[0], dict) else {}
                    ak = str(top_w.get("action_kind") or "")
                    if ak == "raid" or top_w.get("known"):
                        break
            elif kind == "train":
                for _wait in range(24):
                    tick(1)
                    _ws, st_tr = _http("GET", f"{base}/api/game/status?player_id={pid}", headers=H)
                    st_tr = st_tr if isinstance(st_tr, dict) else {}
                    q_tr = (st_tr.get("queues") if isinstance(st_tr.get("queues"), dict) else {}) or {}
                    if not (q_tr.get("train") or []):
                        break
            if kind == "claim":
                m["rewards_claimed"] += 1
            if kind == "market":
                m["market_actions"] += 1
            if kind == "dungeon":
                m["dungeon_actions"] += 1
            if kind == "salvage":
                m["salvage_actions"] += 1
            if kind == "craft":
                m["craft_actions"] += 1

            if on_step is not None:
                on_step(status, dict(m))

            tick(settle)

    # --- verdict ---
    fails: list[str] = []
    if m["idle_steps"] > 0:
        fails.append(f"anti_idle: {m['idle_steps']} idle steps (player had no enabled action)")
    if m["time_to_first_build"] is None:
        fails.append("never built")
    if m["time_to_first_train"] is None:
        fails.append("never trained")
    if m["feed_results_count"] <= 0:
        fails.append("no completion feed results")
    # The loop must CLOSE on combat: the player reaches a first raid against the (now beatable) camp.
    if m["time_to_first_raid"] is None:
        fails.append("never reached a first raid (combat loop did not close)")
    # First HOUR, not just first loop: the player must COLLECT rewards (claiming is part of the loop)
    # and must NOT farm one camp — after the win the camp is on cooldown and the chain moves on.
    if m["rewards_claimed"] < 1:
        fails.append("never claimed a quest reward")
    if m["raid_count"] > 10:
        fails.append(f"farmed the same camp ({m['raid_count']} raids) instead of progressing the chain")
    return _finish(m, notes, ok=not fails, reason="; ".join(fails) if fails else "ok")


def _finish(m: Dict[str, Any], notes: list, *, ok: bool, reason: str) -> Dict[str, Any]:
    return {
        "schema": "player_60min_autoplayer_v1",
        "ok": bool(ok),
        "verdict": "PLAYER_60MIN_LOOP_PASS" if ok else "PLAYER_60MIN_LOOP_FAIL",
        "reason": reason,
        "metrics": m,
        "notes": notes,
    }


def main(argv: list[str] | None = None) -> int:
    from aurion_core.path_policy import guard_repo_write
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--steps", type=int, default=120)
    args = ap.parse_args(argv)
    wd = Path(args.workdir) if args.workdir else (ROOT.parent / "_aurion_work_root" / "player_60min_autoplayer")
    wd = guard_repo_write(wd.resolve())
    doc = run_autoplayer(workdir=wd, max_steps=int(args.steps))
    reports = ROOT / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    guard_repo_write(Path(reports / "player_60min_autoplayer_v1.json").resolve()).write_text(
        json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    guard_repo_write(Path(reports / "player_60min_autoplayer_v1.md").resolve()).write_text(
        f"# 60min Autoplayer — {doc['verdict']}\n\n{doc['reason']}\n\n"
        + "\n".join(f"- **{k}**: {v}" for k, v in doc["metrics"].items()) + "\n", encoding="utf-8")
    print(f"[PLAYER_60MIN_AUTOPLAYER] {doc['verdict']} — {doc['reason']}")
    for k, v in doc["metrics"].items():
        print(f"  {k}: {v}")
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
