from __future__ import annotations

from tools.demo_flow import run_demo


def test_demo_flow_script_e2e(tmp_path):
    wd = tmp_path / "wd"
    res = run_demo(str(wd))
    assert res["ok"] is True
    assert res["reports"]
