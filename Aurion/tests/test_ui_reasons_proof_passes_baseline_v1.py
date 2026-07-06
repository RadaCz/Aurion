from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir
from tools.ui_reasons_proof import export_ui_reasons_proof


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_ui_reasons_proof_passes_baseline_v1(tmp_path: Path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    repo_root = Path(__file__).resolve().parents[1]

    out = export_ui_reasons_proof(repo_root=repo_root, work_root=wd)
    doc = _load_json(out)
    assert doc.get("schema") == "ui_reasons_proof_v1"
    assert bool(doc.get("ok")) is True
