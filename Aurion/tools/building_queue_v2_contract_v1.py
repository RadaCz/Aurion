"""Aurion Building Queue v2 Contract v1 (Patch 712).

Verifies the build queue is not a placeholder — it exposes a structured build
section with an active/queue view and a finish tick, and VILLAGE_BUILD_START
produces a human-readable Last Action Report.

Build section lives in village_state_hint.village_panel.sections with a
'build' schema (village_panel_build_v2): it carries `active` (with finish_tick)
and `queue_preview`.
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


def _build_section(panel: dict[str, Any]) -> dict[str, Any]:
    for s in panel.get("sections") or []:
        if isinstance(s, dict) and "build" in str(s.get("schema", "")).lower():
            return s
    return {}


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil
    from game.mvp.tick_runner import init_workdir, run_tick

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
    init_workdir(str(workdir), seed=12, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "bq_712", "scan_radius": 2, "version": "v712", "player_id": "bq_712",
        })
        player_id = str((beta or {}).get("player_id") or "bq_712")
        village_id = str((beta or {}).get("village_id") or "")
        checks.append(_chk("bootstrap_ok", st == 200 and bool(village_id), f"village_id={village_id}"))

        run_tick(str(workdir), contract_path)

        # build section present before building
        st2, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        panel = ((te or {}).get("village_state_hint") or {}).get("village_panel") or {}
        bsec = _build_section(panel)
        checks.append(_chk("build_section_present", bool(bsec),
                            f"schema={bsec.get('schema')}"))

        has_queue_preview = "queue_preview" in bsec
        checks.append(_chk("queue_preview_present", has_queue_preview,
                            f"queue_preview_type={type(bsec.get('queue_preview')).__name__}"))

        active = bsec.get("active") or {}
        active_has_finish = isinstance(active, dict) and "finish_tick" in active
        checks.append(_chk("active_has_finish_tick", active_has_finish,
                            f"active_keys={sorted(active.keys())[:6]}"))

        # start a build
        st3, bcmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id, "type": "VILLAGE_BUILD_START",
            "payload": {"village_id": village_id, "building": "farm"},
            "client_request_id": "bq_712_build",
        })
        build_wired = st3 in (200, 400) and isinstance(bcmd, dict)
        checks.append(_chk("build_start_wired", build_wired,
                            f"st={st3} keys={list((bcmd or {}).keys())[:4]}"))
        checks.append(_chk("build_writes_lar", bool((bcmd or {}).get("last_action_report_written")),
                            f"written={(bcmd or {}).get('last_action_report_written')}"))

        # LAR human fields
        st4, lar, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/last_action_report?player_id={player_id}")
        lar_ok = isinstance(lar, dict) and all(f in lar for f in _HUMAN_FIELDS)
        checks.append(_chk("lar_has_human_fields", lar_ok,
                            "OK" if lar_ok else f"missing={[f for f in _HUMAN_FIELDS if f not in (lar or {})]}"))

        # after a tick the build queue/active progresses (tile_explain still readable)
        run_tick(str(workdir), contract_path)
        st5, te2, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        checks.append(_chk("tile_explain_ok_after_build_tick", st5 == 200, f"st={st5}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "building_queue_v2_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "bq_712").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "building_queue_712.json").resolve()),
    )
    print(f"[712] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
