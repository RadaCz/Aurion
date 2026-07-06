import pathlib


def test_tick_runner_production_uses_compute_production_ssot_v1() -> None:
    p = pathlib.Path(__file__).resolve().parents[1] / "game" / "mvp" / "tick_runner.py"
    src = p.read_text(encoding="utf-8")

    # SSOT: tick_runner must not hand-build a production snapshot dict.
    assert "production_snapshot_v1" not in src

    # Must compute snapshot via production SSOT wrapper and apply via apply_production.
    assert "snap = compute_village_production_snapshot(" in src
    assert "apply_production(v, snap, 1)" in src

    # Report must reference the exact snapshot variable.
    assert "snapshot=snap" in src
