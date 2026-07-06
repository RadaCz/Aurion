"""Aurion Map Expansion Contract v1 (Patch 721).

Verifies the player has a reason to look at the map and can expand into it:
  - the map endpoint returns tiles
  - tiles expose seen/scanned fog-of-war state
  - a non-village tile offers travel + a claim/interest surface
  - tile_explain stays readable after a TRAVEL_START

Clarity contract over the existing engine; no mechanics added.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil
    from game.mvp.tick_runner import init_workdir, run_tick

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
    init_workdir(str(workdir), seed=21, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "mx_721", "scan_radius": 3, "version": "v721", "player_id": "mx_721",
        })
        player_id = str((beta or {}).get("player_id") or "mx_721")
        checks.append(_chk("bootstrap_ok", st == 200, f"player_id={player_id}"))

        run_tick(str(workdir), contract_path)

        st1, mp, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map?player_id={player_id}&cx=0&cy=0&radius=3")
        map_ok = st1 == 200 and isinstance(mp, dict)
        tiles = (mp or {}).get("tiles")
        checks.append(_chk("map_returns_tiles", map_ok and tiles is not None,
                            f"st={st1} tiles_type={type(tiles).__name__}"))

        st2, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=1&y=0")
        te = te or {}
        checks.append(_chk("tile_has_fog_state", "seen" in te and "scanned" in te,
                            f"seen={te.get('seen')} scanned={te.get('scanned')}"))
        actions = te.get("actions") or []
        checks.append(_chk("tile_offers_travel", "travel_here" in actions or "travel" in str(actions).lower(),
                            f"actions={actions}"))
        s = " ".join(str(k) for k in te.keys()).lower()
        has_claim_surface = "claim" in str(te).lower() or "next_action" in te
        checks.append(_chk("tile_has_claim_or_next_action", has_claim_surface,
                            f"keys={sorted(te.keys())[:8]}"))

        # travel and confirm the map surface stays readable
        st3, tcmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id, "type": "TRAVEL_START",
            "payload": {"to_x": 1, "to_y": 0},
            "client_request_id": "mx_721_travel",
        })
        checks.append(_chk("travel_start_wired", st3 in (200, 400) and isinstance(tcmd, dict),
                            f"st={st3}"))

        run_tick(str(workdir), contract_path)
        st4, te2, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/map/tile_explain?player_id={player_id}&x=1&y=0")
        checks.append(_chk("tile_explain_ok_after_travel", st4 == 200, f"st={st4}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "map_expansion_contract_v1",
        "ok": len(failed) == 0,
        "player_id": player_id,
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_contract(
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "mx_721").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "map_expansion_721.json").resolve()),
    )
    print(f"[721] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
