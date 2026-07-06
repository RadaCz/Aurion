from __future__ import annotations

import json
import tempfile
from pathlib import Path

from game.mvp.tick_runner import init_workdir
from tools.guardian.run_guardian import freeze_world


def test_guardian_freeze_produces_reason_file_v1() -> None:
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d) / 'w'
        init_workdir(str(wd), seed=1, season_length_ticks=10)
        freeze_world(workdir=str(wd), reason='test_freeze')
        rf = wd / 'ops' / 'freeze_reason.json'
        tf = wd / 'ops' / 'freeze_tick.txt'
        assert rf.exists() and tf.exists()
        doc = json.loads(rf.read_text(encoding='utf-8'))
        assert doc.get('schema') == 'freeze_reason_v1'
        assert doc.get('reason') == 'test_freeze'
