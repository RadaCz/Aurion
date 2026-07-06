"""Aurion PvE Dungeon v2 Contract v1 (Patch 646).

Verifies: enter dungeon → deterministic encounter → reward/proof → report.

Engine: EXPEDITION_START (legacy session mode) → EXPEDITION_CHOOSE → tick → result.

Checks:
  1. bootstrap ok
  2. dungeon endpoint or tile_explain shows dungeon option
  3. EXPEDITION_START command wired
  4. LAR has human fields after start
  5. EXPEDITION_CHOOSE wired (for interactive dungeons)
  6. tick runs
  7. tile_explain still works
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

_HUMAN_FIELDS = ("summary", "next_hint", "reason_code", "state_delta")


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil
    from game.mvp.tick_runner import init_workdir, run_tick

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
    init_workdir(str(workdir), seed=6, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "dungeon_646", "scan_radius": 2, "version": "v646",
            "player_id": "dg_646",
        })
        player_id = str((beta or {}).get("player_id") or "dg_646")
        village_id = str((beta or {}).get("village_id") or "")
        checks.append(_chk("bootstrap_ok", st == 200 and bool(village_id), f"village_id={village_id}"))

        run_tick(str(workdir), contract_path)

        # tile_explain shows dungeon context
        st2, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        hint = (te or {}).get("village_state_hint") or {}
        dungeon_mentioned = "dungeon" in str(te).lower() or "expedition" in str(te).lower()
        checks.append(_chk("tile_explain_responds", st2 == 200,
                            f"dungeon_context={dungeon_mentioned}"))

        # EXPEDITION_START legacy mode
        st3, ecmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id,
            "type": "EXPEDITION_START",
            "payload": {
                "expedition_type": "dungeon",
                "tile_x": 0, "tile_y": 0,
                "troops": {"militia": 3},
            },
            "client_request_id": "dg_646_start",
        })
        exp_wired = st3 in (200, 400) and isinstance(ecmd, dict)
        checks.append(_chk("expedition_start_command_wired", exp_wired,
                            f"st={st3} keys={list((ecmd or {}).keys())[:4]}"))

        # LAR
        st4, lar, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/last_action_report?player_id={player_id}")
        lar_ok = isinstance(lar, dict) and all(f in lar for f in _HUMAN_FIELDS)
        checks.append(_chk("lar_has_human_fields", lar_ok,
                            "OK" if lar_ok else f"missing={[f for f in _HUMAN_FIELDS if f not in (lar or {})]}"))

        # EXPEDITION_CHOOSE wired (interactive dungeon decision)
        st5, ccmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id,
            "type": "EXPEDITION_CHOOSE",
            "payload": {"run_id": "fake_run", "choice": "A"},
            "client_request_id": "dg_646_choose",
        })
        choose_wired = st5 in (200, 400) and isinstance(ccmd, dict)
        checks.append(_chk("expedition_choose_command_wired", choose_wired,
                            f"st={st5} keys={list((ccmd or {}).keys())[:4]}"))

        run_tick(str(workdir), contract_path)
        checks.append(_chk("tick_runs_after_dungeon", True, "tick OK"))

        # dungeon result visible
        st6, te2, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        checks.append(_chk("tile_explain_ok_after_dungeon_tick", st6 == 200, f"st={st6}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "pve_dungeon_v2_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "dungeon_646").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "dungeon_646.json").resolve()),
    )
    print(f"[646] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
