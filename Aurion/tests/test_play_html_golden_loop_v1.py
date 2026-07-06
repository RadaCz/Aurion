"""Play.html golden-loop gate as a CI regression (Blok 640).

Boots the real single-origin stack (play.html + /api on one origin) and drives the canonical
player loop build->train->scout->raid->reports, asserting each step against truth. This is the
"player can actually play" guard, distinct from the pure payload-contract test.
"""

from pathlib import Path

import pytest

from tools.play_html_golden_loop_gate_v1 import run_gate

pytestmark = [pytest.mark.gate]


def test_play_html_golden_loop_passes(tmp_path: Path):
    doc = run_gate(workdir=tmp_path / "stack")
    failed = doc.get("failed_steps") or []
    assert doc.get("verdict") == "PLAY_HTML_GOLDEN_LOOP_PASS", f"failed steps: {failed}\n{doc}"
    # Spot-check the two steps that prove the engine truth-path (not just HTTP 200s).
    by = {s["name"]: s for s in doc["steps"]}
    assert by["build_completed"]["ok"], by["build_completed"]
    assert by["train_credited"]["ok"], by["train_credited"]
