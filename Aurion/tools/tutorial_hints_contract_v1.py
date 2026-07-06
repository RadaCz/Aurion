"""Aurion Tutorial Hints Contract v1 (Patch 723).

The game must tell the player what to do next. This verifies the next-step
surfaces are present and actionable from a fresh start:
  - village_panel.suggested_action carries a runnable CTA (command_type)
  - the tile next_action offers a CTA too
  - progress_pressure exists to nudge the player
  - the Last Action Report after a command carries a next_hint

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
    init_workdir(str(workdir), seed=23, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "th_723", "scan_radius": 2, "version": "v723", "player_id": "th_723",
        })
        player_id = str((beta or {}).get("player_id") or "th_723")
        village_id = str((beta or {}).get("village_id") or "")
        checks.append(_chk("bootstrap_ok", st == 200, f"player_id={player_id}"))

        run_tick(str(workdir), contract_path)

        st2, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        te = te or {}
        panel = ((te.get("village_state_hint") or {}).get("village_panel") or {})
        suggested = panel.get("suggested_action") or {}
        has_cta = isinstance(suggested, dict) and bool((suggested.get("cta") or {}).get("command_type"))
        checks.append(_chk("suggested_action_has_runnable_cta", has_cta,
                            f"cta={(suggested.get('cta') or {}).get('command_type') if isinstance(suggested, dict) else None}"))

        next_action = te.get("next_action") or {}
        next_cta = isinstance(next_action, dict) and bool((next_action.get("cta") or {}).get("command_type"))
        checks.append(_chk("tile_next_action_has_cta", next_cta,
                            f"next_cta={(next_action.get('cta') or {}).get('command_type') if isinstance(next_action, dict) else None}"))

        checks.append(_chk("progress_pressure_present", "progress_pressure" in te,
                            f"has_pressure={bool(te.get('progress_pressure'))}"))

        # run the suggested command and confirm a next_hint comes back
        http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id, "type": "VILLAGE_BUILD_START",
            "payload": {"village_id": village_id, "building": "farm"},
            "client_request_id": "th_723_build",
        })
        st3, lar, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/last_action_report?player_id={player_id}")
        next_hint = str((lar or {}).get("next_hint") or "").strip()
        checks.append(_chk("lar_next_hint_nonempty", bool(next_hint),
                            f"next_hint={next_hint[:50]!r}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "tutorial_hints_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "th_723").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "tutorial_hints_723.json").resolve()),
    )
    print(f"[723] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
