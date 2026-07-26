"""Latch tutorial-questline step completion (B7, 2026-07-26).

A tutorial / onboarding quest is a one-time LEARNING step: once its complete_when is satisfied it
must STAY done, even if the underlying live state later regresses — e.g. an expedition (a LATER
tutorial step) sends the militia squad out, dropping TROOP_COUNT below the "Train 3 militia" gate,
or a demolished building drops a BUILDING_LEVEL. Without the latch the passed step re-opens,
quest_rail.active_id regresses backwards, and the guided rail sends the player back to an
already-learned step — a desync loop that strands the player short of the dungeon. Living midgame /
maintenance goals live in OTHER questlines and are NEVER latched here.

Persistence: quest_latch.json in the workdir — a NEW side file, NOT world/players/villages, so it is
outside the deterministic proof key_files (the tick audit post_state hash and the golden baselines
both hash only world/players/villages/audit — unaffected). Deterministic + exactly-once: the latched
id list is sorted + de-duplicated, so re-running a tick on identical state is a byte-identical no-op.
The quest projection (quests_v1.compute_player_quests) ORs this latch into `done`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

# Tutorial (one-time learning) questlines whose completed steps latch. Non-tutorial questlines
# (open_beta_v1, midgame maintenance, ...) stay LIVE and are never latched here.
TUTORIAL_QUESTLINES = frozenset({"tutorial_vs1", "tutorial_v2"})

_LATCH_FILE = "quest_latch.json"


def _read_latch(wd: Path) -> Dict[str, Any]:
    try:
        doc = json.loads((wd / _LATCH_FILE).read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def latched_quest_ids(workdir: str, player_id: str) -> set:
    """The set of tutorial quest ids already latched-done for a player (read-only)."""
    doc = _read_latch(Path(workdir))
    players = doc.get("players") if isinstance(doc.get("players"), dict) else {}
    ids = players.get(str(player_id))
    return {str(x) for x in ids} if isinstance(ids, list) else set()


def _live_completed_ids(wd: Path, pid: str, ql: str, all_set: set) -> set:
    """Live-complete (apply_latch=False) tutorial quest ids for a player, intersected with the
    questline's ids. Empty set on any read/parse error — best-effort, never raises into the tick."""
    from game.mvp.quests_v1 import compute_player_quests

    try:
        res = compute_player_quests(str(wd), player_id=str(pid), questline=ql, apply_latch=False)
    except (OSError, ValueError, TypeError, KeyError):
        return set()
    if not isinstance(res, dict) or not res.get("ok", True):
        return set()
    return {str(q.get("id")) for q in (res.get("quests") or [])
            if isinstance(q, dict) and bool(q.get("done"))} & all_set


def latch_tutorial_quests(workdir: str) -> bool:
    """Tick hook: append newly LIVE-complete tutorial quest ids to quest_latch.json (per player).

    Deterministic + idempotent: only tutorial-questline worlds are scanned; a player already fully
    latched is skipped; the stored list is sorted + de-duplicated. Returns True if anything changed.
    """
    wd = Path(workdir)
    # Resolve the world's questline once — the latch only applies to tutorial learning sequences.
    from game.mvp.quests_v1 import resolve_player_questline, _load_quest_defs

    ql = resolve_player_questline(str(wd))
    if str(ql) not in TUTORIAL_QUESTLINES:
        return False

    try:
        all_set = {str(q.get("id") or "") for q in _load_quest_defs(questline=ql)}
        all_set.discard("")
    except (OSError, ValueError, TypeError, KeyError):
        return False
    if not all_set:
        return False

    try:
        pdoc = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    players = pdoc.get("players") if isinstance(pdoc.get("players"), dict) else {}
    if not isinstance(players, dict):
        return False

    doc = _read_latch(wd)
    latched_map = doc.get("players") if isinstance(doc.get("players"), dict) else {}
    if not isinstance(latched_map, dict):
        latched_map = {}
    changed = False

    for pid in sorted(str(k) for k in players.keys()):
        prev = latched_map.get(pid)
        cur = {str(x) for x in prev} if isinstance(prev, list) else set()
        if cur.issuperset(all_set):
            continue  # fully latched — this player's tutorial is done, skip the scan
        merged = cur | _live_completed_ids(wd, pid, ql, all_set)
        if merged != cur:
            latched_map[pid] = sorted(merged)
            changed = True

    if changed:
        out = {"schema": "quest_latch_v1", "players": latched_map}
        (wd / _LATCH_FILE).write_text(
            json.dumps(out, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8", newline="\n")
    return changed
