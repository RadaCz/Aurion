from __future__ import annotations

import json
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _list_report_texts(reports_dir: Path, *, prefix: str) -> list[str]:
    out: list[str] = []
    for p in sorted(reports_dir.glob(prefix + "*.json")):
        out.append(p.read_text(encoding="utf-8"))
    return out


def test_research_start_complete_claim_deterministic_v1(tmp_path: Path) -> None:
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v1.json")

    def run_flow(wd: Path) -> dict:
        init_workdir(str(wd))
        seed_demo(str(wd))

        # Start a tech with no prereqs.
        write_command(str(wd), "tg_1", "RESEARCH_START", {"tech_id": "industry_1"}, client_request_id="tx_100")
        run(str(wd), contract, ticks=1)

        # Wait for completion (duration_ticks=6; allow +2 slack for safety).
        run(str(wd), contract, ticks=8)

        reports_dir = wd / "reports"
        completed = sorted(reports_dir.glob("research_tg_1_industry_1_*.json"))
        assert completed, "research completion report must exist"

        # Claim is player-facing acknowledgement and should be idempotent.
        write_command(str(wd), "tg_1", "RESEARCH_CLAIM", {"tech_id": "industry_1"}, client_request_id="tx_101")
        run(str(wd), contract, ticks=1)

        claim = sorted(reports_dir.glob("research_claim_tg_1_industry_1_*.json"))
        assert claim, "research claim report must exist"

        players = _read_json(wd / "players.json")
        unlocked = players.get("players", {}).get("tg_1", {}).get("unlocked_tech", [])
        assert "industry_1" in list(unlocked), "claim must ensure unlocked_tech contains the tech"

        research = _read_json(wd / "research.json")
        st = research.get("items", {}).get("tg_1", {})
        assert "industry_1" in list(st.get("completed", []))
        assert "industry_1" in list(st.get("claimed", []))

        return {
            "players": (wd / "players.json").read_text(encoding="utf-8"),
            "research": (wd / "research.json").read_text(encoding="utf-8"),
            "reports_completed": _list_report_texts(reports_dir, prefix="research_tg_1_industry_1_"),
            "reports_claim": _list_report_texts(reports_dir, prefix="research_claim_tg_1_industry_1_"),
        }

    wd1 = tmp_path / "wd1"
    wd2 = tmp_path / "wd2"
    out1 = run_flow(wd1)
    out2 = run_flow(wd2)

    assert out1 == out2, "research loop must be deterministic across fresh workdirs"
