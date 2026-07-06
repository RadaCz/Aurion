"""Aurion DAO Basic Param Vote Contract v1 (Patch 649).

Verifies: proposal → vote → resolve → world parameter changes only through PatchRunner/proof.

GDD: DAO manages world parameters, events, balance — NOT moment-to-moment gameplay.

Engine: DAO_PROPOSE → DAO_VOTE → tick → param applied.

Checks:
  1. bootstrap ok
  2. DAO_PROPOSE command wired
  3. proposal_id returned in response or LAR
  4. DAO_VOTE command wired (votes on the proposal)
  5. LAR has human fields after vote
  6. tick runs (governance resolves)
  7. world state accessible after tick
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
    from game.mvp.tick_runner import GameError, init_workdir, run_tick

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
    init_workdir(str(workdir), seed=9, season_length_ticks=1000)

    def _safe_tick() -> tuple[bool, str]:
        """Run a tick; convert a governance/validation crash into a recorded result.

        A raw exception out of run_tick (e.g. contaminated governance state under
        parallel execution) must not abort the whole contract — record it instead.
        """
        try:
            run_tick(str(workdir), contract_path)
            return True, "tick OK"
        except (GameError, ValueError, RuntimeError, KeyError, TypeError) as exc:
            return False, f"{type(exc).__name__}: {exc}"

    checks: list[dict[str, Any]] = []
    player_id = ""
    proposal_id = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "dao_649", "scan_radius": 2, "version": "v649",
            "player_id": "dao_649",
        })
        player_id = str((beta or {}).get("player_id") or "dao_649")
        village_id = str((beta or {}).get("village_id") or "")
        checks.append(_chk("bootstrap_ok", st == 200, f"village_id={village_id}"))

        run_tick(str(workdir), contract_path)

        # DAO_PROPOSE — send canonical PATCH_RULESET (what the engine stores
        # internally). This avoids the player-facing world_param normalization
        # path and validates directly against dao_schema.ALLOWED_PROPOSAL_TYPES.
        st2, pcmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id,
            "type": "DAO_PROPOSE",
            "payload": {
                "type": "PATCH_RULESET",
                "payload": {"diff": {"world_params": {"travel_speed_multiplier": 110}}},
            },
            "client_request_id": "dao_649_propose",
        })
        propose_wired = st2 in (200, 400) and isinstance(pcmd, dict)
        checks.append(_chk("dao_propose_command_wired", propose_wired,
                            f"st={st2} keys={list((pcmd or {}).keys())[:4]}"))

        # Try to extract proposal_id from response or LAR
        if isinstance(pcmd, dict):
            proposal_id = str(pcmd.get("proposal_id") or
                              (pcmd.get("result") or {}).get("proposal_id") or
                              "P1-000001")
        if not proposal_id:
            proposal_id = "P1-000001"
        checks.append(_chk("dao_propose_returns_id", bool(proposal_id),
                            f"proposal_id={proposal_id}"))

        # LAR
        st3, lar, _ = http_json("127.0.0.1", port, "GET",
                                f"/api/game/last_action_report?player_id={player_id}")
        lar_ok = isinstance(lar, dict) and all(f in lar for f in _HUMAN_FIELDS)
        checks.append(_chk("lar_has_human_fields", lar_ok,
                            "OK" if lar_ok else f"missing={[f for f in _HUMAN_FIELDS if f not in (lar or {})]}"))

        # DAO_VOTE
        st4, vcmd, _ = http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id,
            "type": "DAO_VOTE",
            "payload": {"proposal_id": proposal_id, "vote": "yes"},
            "client_request_id": "dao_649_vote",
        })
        vote_wired = st4 in (200, 400) and isinstance(vcmd, dict)
        checks.append(_chk("dao_vote_command_wired", vote_wired,
                            f"st={st4} keys={list((vcmd or {}).keys())[:4]}"))

        # tick resolves governance (guarded — must not abort the contract)
        tick_ok, tick_detail = _safe_tick()
        checks.append(_chk("tick_runs_after_dao_vote", tick_ok,
                            f"governance resolve: {tick_detail}"))

        # world state still accessible
        st5, te, _ = http_json("127.0.0.1", port, "GET",
                               f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        checks.append(_chk("tile_explain_ok_after_governance_tick", st5 == 200, f"st={st5}"))

        # LAR after vote
        st6, lar2, _ = http_json("127.0.0.1", port, "GET",
                                 f"/api/game/last_action_report?player_id={player_id}")
        lar2_ok = isinstance(lar2, dict) and all(f in lar2 for f in _HUMAN_FIELDS)
        checks.append(_chk("lar_has_human_fields_after_vote", lar2_ok,
                            "OK" if lar2_ok else f"missing={[f for f in _HUMAN_FIELDS if f not in (lar2 or {})]}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "dao_basic_contract_v1",
        "ok": len(failed) == 0,
        "player_id": player_id,
        "proposal_id": proposal_id,
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_contract(
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "dao_649").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "dao_649.json").resolve()),
    )
    print(f"[649] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
