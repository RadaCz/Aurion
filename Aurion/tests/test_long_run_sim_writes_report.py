from __future__ import annotations

from pathlib import Path

from tools.long_run_sim import run_sim


def test_long_run_sim_persists_report(tmp_path: Path) -> None:
    wd = tmp_path / "work"
    res = run_sim(str(wd), ticks=3, seed=0)
    assert "report_path" in res
    rep = Path(str(res["report_path"]))
    assert rep.exists()
    txt = rep.read_text(encoding="utf-8")
    assert "\"ticks\":3" in txt
    assert "\"seed\":0" in txt
