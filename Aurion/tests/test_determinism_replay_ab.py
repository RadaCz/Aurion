import pytest

pytestmark = [pytest.mark.determinism]

from pathlib import Path

from aurion_core.truth import TruthContract, truth_hash
from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command

def _copy_truth(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    contract = TruthContract.v1()
    for rel in contract.truth_files:
        p = src / rel
        if p.exists():
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            (dst / rel).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")

def test_deterministic_replay_ab(tmp_path: Path):
    # Contract used by tick runner.
    contract_path = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    wd0 = tmp_path / "wd0"
    init_workdir(str(wd0), seed=1)

    # Queue a deterministic command (player+village created by tick when applying FOUND_VILLAGE).
    write_command(str(wd0), "tg_123", "FOUND_VILLAGE", {"name": "Alpha"}, client_request_id="r1")

    a0 = tmp_path / "A0"
    b0 = tmp_path / "B0"
    _copy_truth(wd0, a0)
    _copy_truth(wd0, b0)

    for _ in range(2):
        run_tick(str(a0), contract_path=contract_path)
        run_tick(str(b0), contract_path=contract_path)

    assert truth_hash(str(a0)) == truth_hash(str(b0))
