from __future__ import annotations

import json
import shutil
from pathlib import Path

from game.mvp.tick_runner import init_workdir
from tools.ui_reasons_proof import export_ui_reasons_proof


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_ui_reasons_proof_fails_when_missing_code_v1(tmp_path: Path):
    """Deliberately remove a required code and ensure the proof fails deterministically."""

    # Create a minimal repo clone that contains only files consumed by the proof.
    repo_src = Path(__file__).resolve().parents[1]
    repo = tmp_path / "repo"
    (repo / "game/content/ui").mkdir(parents=True)
    (repo / "game/mvp").mkdir(parents=True)

    shutil.copy2(repo_src / "game/mvp/tick_runner.py", repo / "game/mvp/tick_runner.py")
    reasons_p = repo / "game/content/ui/reasons_v1.json"
    reasons = json.loads((repo_src / "game/content/ui/reasons_v1.json").read_text(encoding="utf-8"))
    # Remove a code that is guaranteed to be used by tick_runner (and extracted by the proof).
    missing_code = "WORLD_FROZEN"
    rm = reasons.get("reasons") or {}
    assert missing_code in rm
    rm.pop(missing_code, None)
    reasons_p.write_text(json.dumps(reasons, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Work root is only used as the output target.
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    out = export_ui_reasons_proof(repo_root=repo, work_root=wd)
    doc = _load_json(out)
    assert doc.get("schema") == "ui_reasons_proof_v1"
    assert bool(doc.get("ok")) is False
    missing = set(doc.get("missing_codes") or [])
    assert missing_code in missing
