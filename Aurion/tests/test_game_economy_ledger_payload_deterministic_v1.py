import json
from pathlib import Path

from tools.game_economy_ledger_export import export_game_economy_ledger


def test_game_economy_ledger_payload_deterministic_v1(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"

    export_game_economy_ledger(repo_root=repo_root, work_root=work_root, seed=1)
    report_p = work_root / "reports" / "game_economy_ledger.json"
    payload_p = work_root / "game" / "out" / "artifacts" / "economy_ledger.json"
    b_report_1 = report_p.read_bytes()
    b_payload_1 = payload_p.read_bytes()

    export_game_economy_ledger(repo_root=repo_root, work_root=work_root, seed=1)
    b_report_2 = report_p.read_bytes()
    b_payload_2 = payload_p.read_bytes()

    assert b_report_1 == b_report_2
    assert b_payload_1 == b_payload_2

    report_obj = json.loads(b_report_1.decode("utf-8"))
    supply = report_obj.get("total_supply_by_token")
    assert isinstance(supply, dict)
    assert list(supply.keys()) == sorted(supply.keys())
