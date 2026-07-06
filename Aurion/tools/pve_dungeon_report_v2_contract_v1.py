"""Aurion PvE Dungeon Report v2 Contract v1 (Patch 717).

Verifies entering a dungeon produces a READABLE result: the expedition surface
exists, EXPEDITION_START is wired, and the Last Action Report after a dungeon
action carries the human-readable fields a player needs to understand the
outcome (summary + next_hint + reason_code + state_delta).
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
    init_workdir(str(workdir), seed=17, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "dr_717", "scan_radius": 2, "version": "v717", "player_id": "dr_717",
        })
        player_id = str((beta or {}).get("player_id") or "dr_717")
        checks.append(_chk("bootstrap_ok", st == 200, f"player_id={player_id}"))

        run_tick(str(workdir), contract_path)

        # expedition surface exists on the village tile
        st2, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        has_expedition = "expedition" in (te or {})
        checks.append(_chk("expedition_surface_present", has_expedition,
                            f"tile_keys={sorted((te or {}).keys())[:8]}"))

        st3, ecmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id, "type": "EXPEDITION_START",
            "payload": {"expedition_type": "dungeon", "tile_x": 0, "tile_y": 0,
                        "troops": {"militia": 3}},
            "client_request_id": "dr_717_start",
        })
        checks.append(_chk("expedition_start_wired", st3 in (200, 400) and isinstance(ecmd, dict),
                            f"st={st3} keys={list((ecmd or {}).keys())[:4]}"))

        # the report must be human-readable
        st4, lar, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/last_action_report?player_id={player_id}")
        lar_ok = isinstance(lar, dict) and all(f in lar for f in _HUMAN_FIELDS)
        checks.append(_chk("dungeon_report_human_readable", lar_ok,
                            "OK" if lar_ok else f"missing={[f for f in _HUMAN_FIELDS if f not in (lar or {})]}"))
        summary_nonempty = bool(str((lar or {}).get("summary") or "").strip())
        checks.append(_chk("dungeon_report_summary_nonempty", summary_nonempty,
                            f"summary={str((lar or {}).get('summary') or '')[:50]!r}"))

        run_tick(str(workdir), contract_path)
        st5, te2, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        checks.append(_chk("tile_explain_ok_after_dungeon_tick", st5 == 200, f"st={st5}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "pve_dungeon_report_v2_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "dr_717").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "pve_dungeon_report_717.json").resolve()),
    )
    print(f"[717] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
