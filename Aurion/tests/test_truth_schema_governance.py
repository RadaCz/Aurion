import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir
from aurion_core.schema_registry import validate_doc
from aurion_core.truth import TruthContract


def test_truth_docs_have_schema_version_after_init(tmp_path):
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = TruthContract.v1()
    for rel in contract.truth_files:
        if not rel.endswith(".json"):
            continue
        p = wd / rel
        if not p.exists():
            continue
        doc = json.loads(p.read_text(encoding="utf-8"))
        # must not raise
        validate_doc(p.name, doc)
