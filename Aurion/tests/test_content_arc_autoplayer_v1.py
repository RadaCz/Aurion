from __future__ import annotations

from pathlib import Path

import pytest

from tools.content_arc_autoplayer_v1 import classify, run_content_arc_autoplayer


def test_content_arc_classify_v1() -> None:
    verdict, ok, fails = classify(first_act2_step=80, idle_steps=0, raids=2, max_steps=200)
    assert ok is True
    assert verdict == "CONTENT_ARC_TRANSITION_PASS"
    assert fails == []

    _v, ok2, fails2 = classify(first_act2_step=None, idle_steps=0, raids=1, max_steps=200)
    assert ok2 is False
    assert "never_reached_act_2" in fails2


@pytest.mark.slow_io
@pytest.mark.xdist_group(name="heavy_io")
def test_content_arc_autoplayer_reaches_act2_within_200_steps_v1(tmp_path: Path) -> None:
    doc = run_content_arc_autoplayer(workdir=tmp_path / "arc", max_steps=200)
    assert doc["schema"] == "content_arc_autoplayer_v1"
    assert doc["ok"] is True, doc.get("failed")
    assert doc["verdict"] == "CONTENT_ARC_TRANSITION_PASS"
    assert doc["first_act2_step"] is not None
    assert int(doc["first_act2_step"]) <= 200
