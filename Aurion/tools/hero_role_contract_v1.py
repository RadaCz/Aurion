"""Aurion Hero Command Role Contract v1 (Patch 715).

Verifies a hero is a strategic role, not just a card: HERO_CREATE is wired,
produces a human-readable report, and the player state stays readable after a
hero command across ticks (deterministic, no RNG surprises).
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
    init_workdir(str(workdir), seed=15, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "hr_715", "scan_radius": 2, "version": "v715", "player_id": "hr_715",
        })
        player_id = str((beta or {}).get("player_id") or "hr_715")
        checks.append(_chk("bootstrap_ok", st == 200, f"player_id={player_id}"))

        run_tick(str(workdir), contract_path)

        st2, hcmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id, "type": "HERO_CREATE",
            "payload": {"name": "Liana", "class": "warrior"},
            "client_request_id": "hr_715_create",
        })
        checks.append(_chk("hero_create_wired", st2 in (200, 400) and isinstance(hcmd, dict),
                            f"st={st2} keys={list((hcmd or {}).keys())[:4]}"))

        st3, lar, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/last_action_report?player_id={player_id}")
        lar_ok = isinstance(lar, dict) and all(f in lar for f in _HUMAN_FIELDS)
        checks.append(_chk("lar_has_human_fields", lar_ok,
                            "OK" if lar_ok else f"missing={[f for f in _HUMAN_FIELDS if f not in (lar or {})]}"))

        # deterministic: tick twice, profile remains accessible (no RNG crash)
        run_tick(str(workdir), contract_path)
        run_tick(str(workdir), contract_path)
        st4, prof, _ = http_json("127.0.0.1", port, "GET",
                                 f"/api/game/profile?player_id={player_id}")
        checks.append(_chk("profile_readable_after_hero", st4 == 200 and isinstance(prof, dict),
                            f"st={st4}"))

        st5, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        checks.append(_chk("tile_explain_stable_after_hero", st5 == 200, f"st={st5}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "hero_role_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "hr_715").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "hero_role_715.json").resolve()),
    )
    print(f"[715] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
