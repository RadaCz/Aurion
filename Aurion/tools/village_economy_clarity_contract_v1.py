"""Aurion Village Economy Clarity Contract v1 (Patch 711).

Verifies the village is READABLE to a player — not just that it is wired.
A player must be able to see, from tile_explain alone:

  1. current resources (production.current: wood/clay/iron/food)
  2. production per tick (production.per_tick)
  3. storage caps (production.caps)
  4. buildings with levels (village_panel.buildings)
  5. a suggested next action (village_panel.suggested_action)
  6. a build surface (village_panel.sections with a build schema)
  7. a research surface with a finish tick (village_state_hint.research)

This is a clarity contract over the EXISTING engine; it adds no mechanics.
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
    init_workdir(str(workdir), seed=11, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "vec_711", "scan_radius": 2, "version": "v711", "player_id": "vec_711",
        })
        player_id = str((beta or {}).get("player_id") or "vec_711")
        checks.append(_chk("bootstrap_ok", st == 200, f"player_id={player_id}"))

        run_tick(str(workdir), contract_path)

        st2, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        hint = (te or {}).get("village_state_hint") or {}
        prod = hint.get("production") or {}
        panel = hint.get("village_panel") or {}

        current = prod.get("current") or {}
        res_ok = all(k in current for k in ("wood", "clay", "iron", "food"))
        checks.append(_chk("resources_visible", res_ok, f"current_keys={sorted(current.keys())}"))

        per_tick = prod.get("per_tick") or {}
        pt_ok = isinstance(per_tick, dict) and len(per_tick) >= 1
        checks.append(_chk("production_per_tick_visible", pt_ok, f"per_tick={per_tick}"))

        caps = prod.get("caps") or {}
        caps_ok = isinstance(caps, dict) and len(caps) >= 1
        checks.append(_chk("storage_caps_visible", caps_ok, f"caps_keys={sorted(caps.keys())}"))

        buildings = panel.get("buildings") or {}
        bld_ok = isinstance(buildings, dict) and len(buildings) >= 1
        checks.append(_chk("buildings_with_levels_visible", bld_ok, f"{len(buildings)} buildings"))

        suggested = panel.get("suggested_action")
        sugg_ok = bool(suggested)
        checks.append(_chk("suggested_action_visible", sugg_ok,
                            f"has_suggested={sugg_ok}"))

        sections = panel.get("sections") or []
        has_build_section = any("build" in str(s.get("schema", "")).lower() for s in sections if isinstance(s, dict))
        checks.append(_chk("build_surface_visible", has_build_section,
                            f"sections={len(sections)}"))

        research = hint.get("research") or {}
        research_ok = isinstance(research, dict) and "finish_tick" in research and "options" in research
        checks.append(_chk("research_surface_visible", research_ok,
                            f"research_keys={sorted(research.keys())[:6]}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "village_economy_clarity_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "vec_711").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "village_economy_clarity_711.json").resolve()),
    )
    print(f"[711] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
