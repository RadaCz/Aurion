"""Aurion Map Guidance Contract v1 (Patch 719).

The map must give the player a reason to look at it. The engine does not model
terrain bonuses, but it exposes decision-guiding surfaces on each tile:
map_guidance (recommended target + reason codes), points of interest, progress
pressure, and a next_action CTA. This contract verifies those surfaces are
present and readable so the map drives decisions.

(Reframed from a terrain-bonus contract: terrain modifiers are not in the engine
and adding them would require forbidden tick_runner changes. This verifies the
real map-decision surface instead.)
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
    init_workdir(str(workdir), seed=19, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "mg_719", "scan_radius": 3, "version": "v719", "player_id": "mg_719",
        })
        player_id = str((beta or {}).get("player_id") or "mg_719")
        checks.append(_chk("bootstrap_ok", st == 200, f"player_id={player_id}"))

        run_tick(str(workdir), contract_path)

        # map endpoint returns tiles
        st1, mp, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map?player_id={player_id}&cx=0&cy=0&radius=3")
        map_ok = st1 == 200 and isinstance(mp, dict)
        checks.append(_chk("map_loads", map_ok, f"st={st1}"))

        # adjacent tile exposes decision surfaces
        st2, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=2&y=1")
        te = te or {}
        checks.append(_chk("tile_has_map_guidance", "map_guidance" in te,
                            f"guidance={bool(te.get('map_guidance'))}"))
        guidance = te.get("map_guidance") or {}
        rec = guidance.get("recommended_target") or {}
        checks.append(_chk("guidance_recommends_target", bool(rec) and "reason_codes" in rec,
                            f"reason_codes={rec.get('reason_codes')}"))
        checks.append(_chk("tile_has_next_action", "next_action" in te,
                            f"has_next_action={bool(te.get('next_action'))}"))
        checks.append(_chk("tile_has_progress_pressure", "progress_pressure" in te,
                            f"has_pressure={bool(te.get('progress_pressure'))}"))
        checks.append(_chk("tile_has_poi_surface", "poi" in te,
                            f"has_poi={'poi' in te}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "map_guidance_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "mg_719").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "map_guidance_719.json").resolve()),
    )
    print(f"[719] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
