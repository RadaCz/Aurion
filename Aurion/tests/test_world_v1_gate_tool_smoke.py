from __future__ import annotations
import pytest

pytestmark = [pytest.mark.t0, pytest.mark.smoke, pytest.mark.gate]

from pathlib import Path

def test_world_v1_gate_tool_smoke(tmp_path: Path) -> None:
    """WORLD v1 gate must pass: world proof + replay + economy invariants."""
    from tools.world_v1_gate import run_world_v1_gate

    repo_root = Path(__file__).resolve().parents[1]
    wd = tmp_path / "world_v1_gate"

    res = run_world_v1_gate(repo_root=repo_root, workdir=wd, seed=1)
    assert isinstance(res, dict)
    assert res.get("ok") is True

    # Gate should produce its report via main(); function must still create WORLD report.
    assert (wd / "reports" / "world_v1_report.json").exists()

    replay = res.get("replay")
    assert isinstance(replay, dict)
    assert replay.get("ok") is True

    inv = res.get("invariants")
    assert isinstance(inv, dict)
    assert bool(inv.get("hard_ok")) or bool(inv.get("ok"))
