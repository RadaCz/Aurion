from __future__ import annotations

import json
from pathlib import Path

from tools.season_rollover import season_rollover
from game.mvp.tick_runner import init_workdir


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_rollover_archives_and_reports(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=5)
    rep = season_rollover(wd, apply=True, dry_run=False, reset=False)
    assert "report_path" in rep
    assert "archive_path" in rep
    assert (wd / "reports" / "season_end_S1.json").exists()
    assert (wd / "archives" / "season_S1.zip").exists()


def test_rollover_resets_only_allowed_fields(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=5)
    from game.mvp.demo_seed import seed_demo
    seed_demo(str(wd))
    cfg = {"season": {"reset_fields": {"villages": ["resources"], "world": ["frozen", "season_id", "start_tick"], "players": [], "heroes": []}}}
    _write(wd / "world_config.json", cfg)

    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = vdoc.get("villages", {}).get("v_001")
    v.setdefault("resources", {})
    v["resources"]["wood"] = 99
    _write(wd / "villages.json", vdoc)

    season_rollover(wd, apply=True, dry_run=False, reset=True)
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = vdoc.get("villages", {}).get("v_001")
    assert int(v.get("resources", {}).get("wood") or 0) == 0


def test_rollover_preserves_audit_history(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=5)
    from game.mvp.demo_seed import seed_demo
    seed_demo(str(wd))
    audit_p = wd / "audit.json"
    before = audit_p.read_text(encoding="utf-8")
    season_rollover(wd, apply=True, dry_run=False, reset=True)
    after = audit_p.read_text(encoding="utf-8")
    assert before == after
