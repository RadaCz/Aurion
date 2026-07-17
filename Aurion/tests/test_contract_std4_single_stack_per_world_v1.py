"""CONTRACT std. 4 — one world, one stack: nothing may corrupt the truth.

Playtester iteration 5, finding FF1 (systemic, blocks-loop): state
flip-flopped between reads — dungeon keys 1->0->2->0 without spending,
research_active blinking, a false "world stalled" banner. Root cause
confirmed live: TWO serve_and_smoke stacks (spawned ~1 s apart; the
launcher's port-health check raced) ran their own tickers over the SAME
workdir. The per-process RLock cannot see the other process, so the two
tick loops alternately clobbered each other's persists — the likely root
of R1 (started research evaporating) as well.

Pins: acquire_stack_lock refuses a second live owner with an honest
message, replaces a stale (dead-PID) lock, and run() acquires it before
touching the workdir.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest


def test_second_stack_on_same_workdir_refuses_v1(tmp_path):
    from tools.serve_and_smoke_v1 import acquire_stack_lock

    wd = tmp_path / "w"
    lock = acquire_stack_lock(wd)
    assert lock.is_file() and lock.read_text(encoding="ascii").strip() == str(os.getpid())

    # A "second process" (this test — the PID in the lock is alive) must be
    # refused, loudly and honestly.
    with pytest.raises(SystemExit) as e:
        acquire_stack_lock(wd)
    assert "REFUSING" in str(e.value) and "stop" in str(e.value), (
        f"CONTRACT std.4 FAIL: second stack on the same world did not refuse "
        f"({e.value}) — two tickers corrupt the truth files (iter-5 FF1)."
    )


def test_stale_lock_from_dead_pid_is_replaced_v1(tmp_path):
    from tools.serve_and_smoke_v1 import acquire_stack_lock

    wd = tmp_path / "w"
    wd.mkdir()
    # A hard-killed stack leaves its lock behind; PID 4000000 cannot exist
    # (Windows PIDs stay far below, and the test suite never reaches it).
    (wd / ".stack.lock").write_text("4000000", encoding="ascii")
    lock = acquire_stack_lock(wd)
    assert lock.read_text(encoding="ascii").strip() == str(os.getpid()), (
        "stale lock (dead PID) must be replaced, not brick the launcher"
    )


def test_run_acquires_lock_before_workdirs_v1():
    src = (Path("tools") / "serve_and_smoke_v1.py").read_text(encoding="utf-8")
    m = re.search(r"def run\([\s\S]*?prepare_workdirs\(workdir\)", src)
    assert m and "acquire_stack_lock(workdir)" in m.group(0), (
        "CONTRACT std.4 FAIL: run() does not take the stack lock before "
        "touching the workdir — the FF1 double-ticker returns."
    )
