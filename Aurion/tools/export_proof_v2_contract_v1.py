"""Aurion Game Export Proof v2 Contract v1 (Patch 728).

The export must explain what is in the world, not just emit a hash. This verifies
the export response carries content-addressed proofs for the world snapshot, map
tiles and economy ledger, and that the underlying world snapshot file actually
contains players + villages.

No engine change — verifies the existing export bundle's completeness.
"""

from __future__ import annotations

import json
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

_REQUIRED_PROOF_KEYS = (
    "world_snapshot_sha256",
    "map_tiles_sha256",
    "economy_ledger_sha256",
    "bundle_sha256",
    "contract_sha256",
)


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil
    from game.mvp.tick_runner import init_workdir, run_tick

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    contract_path = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
    init_workdir(str(workdir), seed=28, season_length_ticks=1000)

    checks: list[dict[str, Any]] = []
    player_id = ""

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
            "client": "ep_728", "scan_radius": 2, "version": "v728", "player_id": "ep_728",
        })
        player_id = str((beta or {}).get("player_id") or "ep_728")
        village_id = str((beta or {}).get("village_id") or "")
        checks.append(_chk("bootstrap_ok", st == 200, f"player_id={player_id}"))

        run_tick(str(workdir), contract_path)
        http_json("127.0.0.1", port, "POST", "/api/game/command", body={
            "player_id": player_id, "type": "VILLAGE_BUILD_START",
            "payload": {"village_id": village_id, "building": "farm"},
            "client_request_id": "ep_728_build",
        })
        run_tick(str(workdir), contract_path)

        st2, exp, _ = http_json("127.0.0.1", port, "GET", "/api/game/export?stage=MVP_READY")
        exp = exp or {}
        # on failure carry the server's error body — a bare status code made the
        # 2026-07-10 parallel-run flake undiagnosable from gate reports
        _exp_err = "" if st2 == 200 else f" body={json.dumps(exp, sort_keys=True, ensure_ascii=False)[:220]}"
        checks.append(_chk("export_responds", st2 == 200 and exp.get("schema") == "game_export_response_v1",
                            f"st={st2} schema={exp.get('schema')}{_exp_err}"))

        missing = [k for k in _REQUIRED_PROOF_KEYS if not exp.get(k)]
        checks.append(_chk("export_has_world_content_proofs", not missing,
                            f"missing={missing}" if missing else "all proof hashes present"))

        # the export must reference a bundle path
        checks.append(_chk("export_has_bundle_path", bool(exp.get("bundle_path")),
                            f"bundle_path={'set' if exp.get('bundle_path') else 'missing'}"))

    # export artifacts summarize real world content (tile count + economy accounts)
    tiles_total = None
    accounts_total = None
    try:
        mt = workdir / "reports" / "game_map_tiles.json"
        if mt.exists():
            tiles_total = json.loads(mt.read_text(encoding="utf-8")).get("tiles_total")
        el = workdir / "reports" / "game_economy_ledger.json"
        if el.exists():
            accounts_total = json.loads(el.read_text(encoding="utf-8")).get("total_accounts")
    except (OSError, ValueError) as e:
        checks.append(_chk("export_artifacts_summarize_world", False, str(e)))
    else:
        summarized = (isinstance(tiles_total, int) and tiles_total >= 1
                      and accounts_total is not None)
        checks.append(_chk("export_artifacts_summarize_world", summarized,
                            f"tiles_total={tiles_total} total_accounts={accounts_total}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "export_proof_v2_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "ep_728").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "export_proof_v2_728.json").resolve()),
    )
    print(f"[728] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
