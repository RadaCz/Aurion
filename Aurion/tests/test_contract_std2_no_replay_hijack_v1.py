"""CONTRACT std. 2 — nothing auto-opens over the player's input on boot.

Playtester iteration 4, finding V1 (blocks-loop): after the first victory,
EVERY page load auto-opened the replay viewer (z=100, input-capturing)
over the victory card (z=80) — the first click anywhere went into
invisible replay controls, "Claim reward" worked only on the second try,
and in EN the stack could not be closed at all. Sibling C-B: the victory
card itself re-opened on every boot for 600+ ticks (in-memory dedupe).

Pins (static, on the client source):
  1. detectCombatVictoryReplay no longer auto-opens anything;
  2. the replay-prompt dedupe persists across reloads (localStorage, not
     sessionStorage);
  3. detectArrivedCombatReplay never opens over a visible victory card;
  4. the victory card dedupe persists across reloads.
"""

from __future__ import annotations

import re
from pathlib import Path

# Absolute, anchored to the repo root — a bare relative Path reads against the
# process CWD, so this test failed with FileNotFoundError whenever a co-worker
# under `-n auto` chdir'd the process (the real "std2 flakes in parallel" cause;
# an xdist_group would not have helped a process-wide CWD change).
REPO = Path(__file__).resolve().parents[1]
COMBAT_JS = REPO / "aurion_web" / "js" / "combat.js"
SHELL_JS = REPO / "aurion_web" / "js" / "shell.js"


def _fn_body(src: str, name: str) -> str:
    m = re.search(rf"function {name}\([^)]*\)\{{([\s\S]*?)\n\}}", src)
    assert m, f"{name} not found"
    return m.group(1)


def test_victory_replay_does_not_auto_open_v1():
    src = COMBAT_JS.read_text(encoding="utf-8")
    body = _fn_body(src, "detectCombatVictoryReplay")
    assert "promptWatchReplay" not in body and "openReplayViewer" not in body, (
        "CONTRACT std.2 FAIL: detectCombatVictoryReplay auto-opens the "
        "replay viewer over the victory card — the input-hijack stack from "
        "iter-4 finding V1."
    )


def test_replay_prompt_dedupe_survives_reload_v1():
    src = COMBAT_JS.read_text(encoding="utf-8")
    for fn in ("promptWatchReplay", "detectArrivedCombatReplay"):
        body = _fn_body(src, fn)
        assert "sessionStorage.getItem(LAST_REPLAY_PROMPT_KEY" not in body, (
            f"CONTRACT std.2 FAIL: {fn} dedupes the auto-replay in "
            f"sessionStorage — it re-fires on every new boot/tab."
        )
        assert "localStorage" in body, f"{fn} lost its dedupe entirely"


def test_march_replay_skips_visible_victory_card_v1():
    src = COMBAT_JS.read_text(encoding="utf-8")
    body = _fn_body(src, "detectArrivedCombatReplay")
    assert "victoryMoment" in body, (
        "CONTRACT std.2 FAIL: the march-return auto-replay does not check "
        "for a visible victory card — the z=100-over-z=80 stack returns."
    )


def test_victory_card_dedupe_survives_reload_v1():
    src = SHELL_JS.read_text(encoding="utf-8")
    body = _fn_body(src, "checkVictoryMoment")
    assert "localStorage" in body, (
        "CONTRACT std.2 FAIL: the victory card dedupe is in-memory only — "
        "the card (with its scene bleed) re-opens on every boot for as "
        "long as the victory stays in the feed (iter-4 C-B)."
    )
