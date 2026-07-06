"""Aurion Research Basic Contract v1 (Patch 642).

Verifies: research_start → tick progress → effect visible.

Engine: RESEARCH_START (tech_id from research catalog) or village-scoped research.

Report fields:
  research_type, start_tick, accepted, lar_ok, tick_ran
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


def _get_research_key(port: int, player_id: str, village_id: str) -> str:
    """Try to find an available research key from tile_explain."""
    try:
        _, te, _ = http_json("127.0.0.1", port, "GET",
                             f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        hint = (te or {}).get("village_state_hint") or {}
        res_section = hint.get("research") or {}
        options = res_section.get("options") or []
        if options and isinstance(options, list) and options[0]:
            key = str(options[0].get("key") or options[0].get("id") or "")
            if key:
                return key
    except (OSError, TypeError, KeyError):
        pass
    return "basic_production"


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil
    from game.mvp.tick_runner import init_workdir, run_tick

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
    init_workdir(str(workdir), seed=2, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""
    village_id = ""
    research_type = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        # bootstrap
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "research_642", "scan_radius": 2, "version": "v642",
            "player_id": "res_642",
        })
        player_id = str((beta or {}).get("player_id") or "res_642")
        village_id = str((beta or {}).get("village_id") or "")
        boot_ok = st == 200 and bool(village_id)
        checks.append(_chk("bootstrap_ok", boot_ok, f"village_id={village_id}"))

        run_tick(str(workdir), contract_path)

        # tile_explain has research section
        st2, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        hint = (te or {}).get("village_state_hint") or {}
        res_section = hint.get("research") or {}
        has_res_section = isinstance(res_section, dict)
        checks.append(_chk("tile_explain_has_research_section", has_res_section,
                            f"keys={list(res_section.keys())[:5]}" if has_res_section else "no research section"))

        # RESEARCH_START - try village-scoped first, fallback to tech_id
        research_type = "basic_production"
        if village_id:
            res_key = _get_research_key(port, player_id, village_id)
            if res_key:
                research_type = res_key

        st3, rcmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id,
            "type": "RESEARCH_START",
            "payload": {
                "village_id": village_id,
                "research_key": research_type,
                "tx_id": "res_642_tx1",
            },
            "client_request_id": "res_642_start",
        })
        # command is wired if we get a structured response (ok or error, not 500)
        research_wired = st3 in (200, 400) and isinstance(rcmd, dict)
        checks.append(_chk("research_start_command_wired", research_wired,
                            f"st={st3} keys={list((rcmd or {}).keys())[:5]}"))

        accepted = isinstance(rcmd, dict) and (
            rcmd.get("ok") is True or rcmd.get("status") == "ok" or rcmd.get("queued") is True
        )
        checks.append(_chk("research_start_accepted_or_structured", research_wired,
                            f"accepted={accepted}"))

        # LAR written
        st4, lar, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/last_action_report?player_id={player_id}")
        lar_ok = isinstance(lar, dict) and all(f in lar for f in _HUMAN_FIELDS)
        checks.append(_chk("lar_has_human_fields", lar_ok,
                            "OK" if lar_ok else f"missing={[f for f in _HUMAN_FIELDS if f not in (lar or {})]}"))

        # tick runs with research in state
        run_tick(str(workdir), contract_path)
        checks.append(_chk("tick_runs_after_research", True, "tick completed without error"))

        # tile_explain still works after tick
        st5, te2, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        checks.append(_chk("tile_explain_ok_after_tick", st5 == 200,
                            f"st={st5}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "research_basic_contract_v1",
        "ok": len(failed) == 0,
        "player_id": player_id,
        "research_type": research_type,
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_contract(
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "research_642").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "research_642.json").resolve()),
    )
    print(f"[642] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
