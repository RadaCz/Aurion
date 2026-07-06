from __future__ import annotations

from pathlib import Path


def test_truth_hash_excludes_ops_files(tmp_path: Path) -> None:
    """Ops artifacts must not affect truth_hash.

    We intentionally write files into workdir/ops and ensure truth_hash stays the same.
    """

    from game.mvp.tick_runner import init_workdir
    from aurion_core.truth import truth_hash

    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=1)

    h1 = truth_hash(wd)

    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    (ops / "ingest_results.json").write_text("{\"x\":1}\n", encoding="utf-8")
    (ops / "command_dedupe.json").write_text("{\"y\":2}\n", encoding="utf-8")
    (ops / "activity_index.json").write_text("{\"z\":3}\n", encoding="utf-8")

    h2 = truth_hash(wd)
    assert h2 == h1
