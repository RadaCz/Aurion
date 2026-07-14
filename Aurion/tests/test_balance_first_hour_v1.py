"""First-hour balance probe (v660): early pacing stays good; the combat-balance gap stays tracked."""

import json
from pathlib import Path

import pytest

from tools.balance_first_hour_probe_v1 import run_probe, CONFIG

pytestmark = [pytest.mark.gate]


def test_balance_config_has_thresholds():
    cfg = json.loads(Path(CONFIG).read_text(encoding="utf-8"))
    for k in ("max_ticks_to_first_build", "max_ticks_to_first_train", "max_ticks_to_first_scout",
              "max_idle_steps", "max_rejection_rate"):
        assert k in cfg


# Round 10 R10-8: this probe spawns a subprocess bot that walks the economy
# chain deep; under -n auto CPU saturation the same TimeoutError class as
# boredom_proxy (R10-4) and curl_smoke can trigger. Solo runs pass reliably.
# Serialize with heavy_io so it takes turns with the other subprocess-bot
# tests instead of racing them for host resources.
@pytest.mark.xdist_group(name="heavy_io")
def test_first_hour_pacing_passes_and_reports_combat_gap():
    doc = run_probe(steps=55)  # the chain goes economy->territory->combat deep; needs room to progress
    assert doc["verdict"] == "FIRST_HOUR_BALANCE_PASS", [c for c in doc["checks"] if not c["ok"]]
    # the combat-balance measurement is present (and currently a known GAP, not a freeze)
    rb = doc["raid_balance"]
    assert "starter_npc_effective_defense" in rb and isinstance(rb["first_raid_reachable_early"], bool)
