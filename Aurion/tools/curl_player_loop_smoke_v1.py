"""Curl-equivalent player golden-loop smoke against a live or local Game API.

Runs the canonical first-hour path over HTTP (same endpoints as play.html):
  health -> beta/start -> status/player_flow/ui -> build -> wait ticks ->
  train -> scout -> raid -> reports -> quest claim (if ready)

Exit 0 on PASS, 2 on FAIL. Does not mutate game mechanics.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from game.mvp.quests_v1 import building_level


@dataclass
class SmokeCtx:
    base: str
    player_id: str = ""
    session_token: str = ""
    steps: list[dict[str, Any]] = field(default_factory=list)

    def step(self, name: str, ok: bool, detail: str = "") -> bool:
        self.steps.append({"name": name, "ok": bool(ok), "detail": str(detail)})
        tag = "OK" if ok else "FAIL"
        print(f"[{tag}] {name}" + (f" — {detail}" if detail else ""))
        return bool(ok)


def _http(ctx: SmokeCtx, method: str, path: str, *, body: Optional[dict] = None, timeout: float = 12.0) -> tuple[int, Any]:
    url = ctx.base.rstrip("/") + path
    hdrs: dict[str, str] = {"Accept": "application/json"}
    if ctx.session_token:
        hdrs["X-AURION-SESSION"] = ctx.session_token
    data = json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8") if body is not None else None
    if data is not None:
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            try:
                return int(resp.status), json.loads(raw)
            except json.JSONDecodeError:
                return int(resp.status), raw.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return int(e.code), json.loads(raw)
        except json.JSONDecodeError:
            return int(e.code), {"raw": raw.decode("utf-8", errors="replace")}


def _crid(tag: str) -> str:
    return f"smoke_{tag}_{int(time.time() * 1000) % 100000}"


def _village_buildings(status: dict) -> dict:
    v = status.get("village") if isinstance(status.get("village"), dict) else {}
    b = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
    return b


def _wait_build(ctx: SmokeCtx, *, building: str, timeout_s: float = 30.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        st, status = _http(ctx, "GET", f"/api/game/status?player_id={ctx.player_id}")
        if st != 200:
            time.sleep(1.5)
            continue
        blds = _village_buildings(status if isinstance(status, dict) else {})
        if building_level(blds, building) >= 1:
            return True
        time.sleep(1.5)
    return False


def _advance_ticks(ctx: SmokeCtx, n: int) -> bool:
    st, res = _http(ctx, "POST", f"/api/game/dev/tick?n={int(n)}", body={})
    return st == 200 and isinstance(res, dict) and res.get("ok") is True


def _pick_build_action(pf: dict) -> tuple[str, str]:
    for a in pf.get("available_actions") or []:
        if not isinstance(a, dict):
            continue
        if str(a.get("id", "")).startswith("build_") and a.get("enabled") is not False:
            q = a.get("query") if isinstance(a.get("query"), dict) else {}
            b = str(q.get("building") or "crop_field")
            return str(a.get("id") or ""), b
    return "build_farm", "crop_field"


def run_smoke(*, base_url: str, use_dev_tick: bool = False, tick_wait_s: float = 30.0) -> dict[str, Any]:
    ctx = SmokeCtx(base=base_url.rstrip("/"))
    ok = True

    st, health = _http(ctx, "GET", "/api/health")
    ok &= ctx.step("health", st == 200 and isinstance(health, dict) and health.get("status") == "ok", f"st={st}")

    st, gh = _http(ctx, "GET", "/api/game/health")
    ok &= ctx.step("game_health", st == 200 and isinstance(gh, dict), f"tick={gh.get('tick') if isinstance(gh, dict) else '?'}")

    st, beta = _http(ctx, "POST", "/api/game/beta/start", body={"client": "curl_player_loop_smoke_v1", "scan_radius": 3, "version": "v601"})
    ctx.player_id = str((beta or {}).get("player_id") or "") if isinstance(beta, dict) else ""
    ctx.session_token = str((beta or {}).get("session_token") or "") if isinstance(beta, dict) else ""
    ok &= ctx.step("beta_start", st == 200 and bool(ctx.player_id), f"st={st} player={ctx.player_id}")
    if not ctx.player_id:
        return {"ok": False, "steps": ctx.steps}

    st, status = _http(ctx, "GET", f"/api/game/status?player_id={ctx.player_id}")
    ok &= ctx.step("status", st == 200 and isinstance(status, dict) and status.get("village_id"), f"st={st}")

    st, pf = _http(ctx, "GET", f"/api/game/player_flow?player_id={ctx.player_id}")
    ok &= ctx.step(
        "player_flow",
        st == 200 and isinstance(pf, dict) and pf.get("schema") == "player_flow_v1",
        f"phase={(pf or {}).get('phase') if isinstance(pf, dict) else '?'}",
    )

    for route in ("/api/game/ui/home", "/api/game/ui/world"):
        st, ui = _http(ctx, "GET", f"{route}?player_id={ctx.player_id}")
        ok &= ctx.step(route.split("/")[-1], st == 200 and isinstance(ui, dict), f"st={st}")

    build_id, build_key = _pick_build_action(pf if isinstance(pf, dict) else {})
    st, built = _http(
        ctx,
        "POST",
        f"/api/game/quick/build?building={build_key}",
        body={"player_id": ctx.player_id, "client_request_id": _crid("build")},
    )
    ok &= ctx.step("quick_build", st == 200 and isinstance(built, dict) and built.get("status") == "ok", f"st={st} building={build_key}")

    if use_dev_tick:
        ok &= ctx.step("dev_tick_build", _advance_ticks(ctx, 8), "advanced 8 ticks via /api/game/dev/tick")
        st, status = _http(ctx, "GET", f"/api/game/status?player_id={ctx.player_id}")
        build_done = building_level(_village_buildings(status if isinstance(status, dict) else {}), "farm") >= 1
    else:
        build_done = _wait_build(ctx, building="farm", timeout_s=tick_wait_s)
        st, status = _http(ctx, "GET", f"/api/game/status?player_id={ctx.player_id}")
    ok &= ctx.step("build_completed", build_done, f"building_level(farm)>={1} via {build_id}")

    # warehouse + barracks for train/scout/raid loop
    for extra in ("warehouse", "barracks"):
        if building_level(_village_buildings(status if isinstance(status, dict) else {}), extra) >= 1:
            continue
        st, _ = _http(
            ctx,
            "POST",
            f"/api/game/quick/build?building={extra}",
            body={"player_id": ctx.player_id, "client_request_id": _crid(extra)},
        )
        if use_dev_tick:
            _advance_ticks(ctx, 8)
        else:
            _wait_build(ctx, building=extra, timeout_s=tick_wait_s)
        st, status = _http(ctx, "GET", f"/api/game/status?player_id={ctx.player_id}")

    mil_before = int(((status or {}).get("troops") or {}).get("militia") or 0) if isinstance(status, dict) else 0
    st, trained = _http(
        ctx,
        "POST",
        "/api/game/quick/train?unit=militia&n=3",
        body={"player_id": ctx.player_id, "client_request_id": _crid("train")},
    )
    ok &= ctx.step("quick_train", st == 200 and isinstance(trained, dict), f"st={st}")
    if use_dev_tick:
        _advance_ticks(ctx, 8)
    else:
        deadline = time.time() + tick_wait_s
        while time.time() < deadline:
            st, status = _http(ctx, "GET", f"/api/game/status?player_id={ctx.player_id}")
            mil = int(((status or {}).get("troops") or {}).get("militia") or 0) if isinstance(status, dict) else 0
            if mil > mil_before:
                break
            time.sleep(1.5)
    st, status = _http(ctx, "GET", f"/api/game/status?player_id={ctx.player_id}")
    mil_after = int(((status or {}).get("troops") or {}).get("militia") or 0) if isinstance(status, dict) else 0
    ok &= ctx.step("train_credited", mil_after > mil_before, f"militia {mil_before}->{mil_after}")

    mine = next(
        (z for z in (status.get("villages_all") or []) if isinstance(z, dict) and z.get("id") == status.get("village_id")),
        {},
    ) if isinstance(status, dict) else {}
    npc = next(
        (z for z in (status.get("villages_all") or []) if isinstance(z, dict) and str(z.get("owner_id") or "").startswith("npc")),
        {},
    ) if isinstance(status, dict) else {}
    sx, sy = int(mine.get("x") or 0), int(mine.get("y") or 0)

    # v709 fail-closed contract: with no scouts home the route rejects NOW
    # (400 no_scouts), not one tick later in the feed. Prove it, then take the
    # honest path: train scouts in the barracks, then the scout is accepted.
    st, rej = _http(
        ctx,
        "POST",
        "/api/game/quick/scout",
        body={"x": sx + 1, "y": sy, "player_id": ctx.player_id, "client_request_id": _crid("scout0")},
    )
    rcode = str((rej or {}).get("error") or "") if isinstance(rej, dict) else ""
    ok &= ctx.step("scout_fail_closed", st == 400 and rcode == "no_scouts", f"st={st} error={rcode}")
    st, _ = _http(
        ctx,
        "POST",
        "/api/game/quick/train?unit=scout&n=2",
        body={"player_id": ctx.player_id, "client_request_id": _crid("trainscout")},
    )
    ok &= ctx.step("scout_train", st == 200, f"st={st}")
    if use_dev_tick:
        _advance_ticks(ctx, 8)
    else:
        deadline = time.time() + tick_wait_s
        while time.time() < deadline:
            st, status = _http(ctx, "GET", f"/api/game/status?player_id={ctx.player_id}")
            if int(((status or {}).get("troops") or {}).get("scout") or 0) >= 1:
                break
            time.sleep(1.5)
    st, scouted = _http(
        ctx,
        "POST",
        "/api/game/quick/scout",
        body={"x": sx + 1, "y": sy, "player_id": ctx.player_id, "client_request_id": _crid("scout")},
    )
    ok &= ctx.step("quick_scout", st == 200, f"st={st} target=({sx+1},{sy})")
    if use_dev_tick:
        _advance_ticks(ctx, 4)

    raided = False
    if npc:
        st, raid = _http(
            ctx,
            "POST",
            "/api/game/quick/raid",
            body={"x": int(npc.get("x")), "y": int(npc.get("y")), "player_id": ctx.player_id, "client_request_id": _crid("raid")},
        )
        raided = st == 200
        ok &= ctx.step("quick_raid", raided, f"st={st} npc=({npc.get('x')},{npc.get('y')})")
        if use_dev_tick:
            _advance_ticks(ctx, 8)
    else:
        ok &= ctx.step("quick_raid", False, "no npc village in status")

    st, reports = _http(ctx, "GET", f"/api/game/reports/recent?limit=10&player_id={ctx.player_id}")
    items = (reports or {}).get("items") if isinstance(reports, dict) else []
    ok &= ctx.step("reports_recent", st == 200 and isinstance(items, list), f"count={len(items) if isinstance(items, list) else 0}")

    st, status = _http(ctx, "GET", f"/api/game/status?player_id={ctx.player_id}")
    claimable = ((status or {}).get("quest_rail") or {}).get("claimable") if isinstance(status, dict) else []
    if isinstance(claimable, list) and claimable:
        qid = str(claimable[0].get("id") or "")
        st, claimed = _http(
            ctx,
            "POST",
            "/api/game/quests/claim",
            body={"player_id": ctx.player_id, "quest_id": qid, "client_request_id": _crid("claim")},
        )
        ok &= ctx.step("quest_claim", st == 200, f"st={st} quest={qid}")
    else:
        ctx.step("quest_claim", True, "skipped — nothing claimable yet")

    return {"ok": bool(ok), "player_id": ctx.player_id, "steps": ctx.steps}


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Player golden-loop HTTP smoke (curl equivalent)")
    p.add_argument("--base-url", default="http://127.0.0.1:8080", help="Running Game API base URL")
    p.add_argument("--use-dev-tick", action="store_true", help="Advance ticks via /api/game/dev/tick (requires AURION_DEV_MODE=1)")
    p.add_argument("--tick-wait-s", type=float, default=35.0, help="Max seconds to wait for ticker-driven completion")
    args = p.parse_args(argv)
    doc = run_smoke(base_url=str(args.base_url), use_dev_tick=bool(args.use_dev_tick), tick_wait_s=float(args.tick_wait_s))
    print("[SMOKE]", "PASS" if doc.get("ok") else "FAIL")
    return 0 if doc.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
