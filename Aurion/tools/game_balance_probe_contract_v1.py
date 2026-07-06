"""Aurion Game Balance Probe Contract v1 (Patch 726).

Sanity-checks the core economy numbers so the first session is not broken or
degenerate. Verifies (deterministically, from a fresh start):
  - resource production per tick is positive for every resource
  - storage caps are above the starting stock (room to grow)
  - research options carry a positive duration and a defined cost
  - a build CTA has a defined cost

This probes balance sanity; it does not change any numbers (no engine edits).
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
    init_workdir(str(workdir), seed=26, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "gb_726", "scan_radius": 2, "version": "v726", "player_id": "gb_726",
        })
        player_id = str((beta or {}).get("player_id") or "gb_726")
        checks.append(_chk("bootstrap_ok", st == 200, f"player_id={player_id}"))

        run_tick(str(workdir), contract_path)

        st2, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        hint = (te or {}).get("village_state_hint") or {}
        prod = hint.get("production") or {}
        per_tick = prod.get("per_tick") or {}
        caps = prod.get("caps") or {}
        current = prod.get("current") or {}

        pt_positive = bool(per_tick) and all(isinstance(v, (int, float)) and v > 0 for v in per_tick.values())
        checks.append(_chk("production_per_tick_positive", pt_positive, f"per_tick={per_tick}"))

        caps_above_start = bool(caps) and all(
            float(caps.get(k, 0)) > float(current.get(k, 0)) for k in caps
        )
        checks.append(_chk("storage_caps_above_stock", caps_above_start,
                            f"caps={caps} current={current}"))

        research = hint.get("research") or {}
        options = research.get("options") or []
        dur_ok = bool(options) and all(
            isinstance(o, dict) and isinstance(o.get("duration_ticks"), int)
            and o["duration_ticks"] > 0 and "cost" in o
            for o in options
        )
        checks.append(_chk("research_durations_and_costs_defined", dur_ok,
                            f"n_options={len(options)}"))

        panel = hint.get("village_panel") or {}
        sections = panel.get("sections") or []
        build_costs_defined = False
        for s in sections:
            if isinstance(s, dict) and "build" in str(s.get("schema", "")).lower():
                opts = s.get("options") or []
                build_costs_defined = bool(opts) and all("cost" in o for o in opts if isinstance(o, dict))
                break
        checks.append(_chk("build_costs_defined", build_costs_defined,
                            f"build_section_found={build_costs_defined}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "game_balance_probe_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "gb_726").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "game_balance_probe_726.json").resolve()),
    )
    print(f"[726] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
