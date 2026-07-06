from __future__ import annotations

from pathlib import Path


def test_bootstrap_is_idempotent(tmp_path: Path) -> None:
    """Bootstrap twice -> bytes identical.

    This test is a hard determinism gate: the bootstrap must not rewrite or mutate
    the evidence file once created.
    """

    from tools.pytest_ship_evidence_bootstrap import bootstrap_pytest_ship_evidence

    work_root = tmp_path / "work"
    out1 = bootstrap_pytest_ship_evidence(work_root=work_root)
    b1 = out1.read_bytes()

    out2 = bootstrap_pytest_ship_evidence(work_root=work_root)
    b2 = out2.read_bytes()

    assert out1 == out2
    assert b1 == b2
