"""C8 (Phase C-close, 2026-07-29): dev-only jump-state helper.

Playtester (2026-07-29) couldn't walk the Depths chain end-to-end because
the tutorial rail is 19 quests deep and completing it manually via the UI
takes ~an hour. This CLI fast-forwards a test workdir past the tutorial by
seeding two deterministic state files:

  1. players.json — appends every tutorial questline id to the player's
     claimed_quests list, so compute_player_quests treats them as claimed
     and quest_rail.active becomes None → all_complete=True → status_cli
     swaps the rail to depths_v1.
  2. player_stats.json — sets npc_tier1_wins to a positive value so the
     first_combat_done flag carries over into the depths chapter (matches
     the tutorial's t2_npc_win completion).

This is a VERIFICATION TOOL, not a new engine mechanic. It only writes
files the engine already reads; no code path grows. Refuses to run inside
a workdir whose path contains `prod` — that's the only safety net; the
rest of the world.json / villages.json / commands log is untouched.

Usage:
  py -3.10 -m tools.dev_jump_quest_state \\
      --workdir _aurion_work_root/serve_and_smoke/game_work \\
      --player-id guest_00007 \\
      --to-questline depths_v1

Exit non-zero on refusal or missing workdir.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


# Union of tutorial_questline_vs1.json (19 quests, world_config.vertical_slice.enabled)
# AND tutorial_questline_v2.json (25 quests, default). Helper works regardless of
# which questline resolve_player_questline picks. Loaded at import time from the
# actual JSON so a content drop doesn't leave a stale hardcoded list.
def _load_tutorial_ids() -> list[str]:
    root = Path(__file__).resolve().parents[1]
    ids: set[str] = set()
    for fname in ("tutorial_questline_vs1.json", "tutorial_questline_v2.json"):
        p = root / "game" / "content" / "quests" / fname
        if not p.exists():
            continue
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            continue
        for ql in (doc.get("questlines") or {}).values():
            if not isinstance(ql, dict):
                continue
            for q in ql.get("quests") or []:
                if isinstance(q, dict) and q.get("id"):
                    ids.add(str(q["id"]))
    return sorted(ids)


TUTORIAL_QUEST_IDS = _load_tutorial_ids()


def _read_json(p: Path, default):
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return default


def _write_json(p: Path, doc) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")


_PROD_PATH_TOKENS = ("prod", "production", "prod_workdir", "aurion_prod")


def _refuse_if_prod_workdir(wd: Path) -> None:
    # Word-boundary match on path segments, not substring — "produces" would
    # falsely match otherwise. A segment counts as prod-shaped when the
    # underscore/dash-separated words include "prod" or "production".
    import re as _re
    for pt in wd.parts:
        words = _re.split(r"[_\-\.\s]+", pt.lower())
        if any(w in _PROD_PATH_TOKENS for w in words):
            raise SystemExit(
                f"REFUSING to write inside a prod-shaped workdir: {wd}\n"
                "This tool is dev-scaffold only. Point --workdir at "
                "_aurion_work_root/serve_and_smoke/game_work or a test workdir."
            )
    # Also refuse to write inside the repo root — the engine's own guard.
    repo_root = Path(__file__).resolve().parents[1]
    try:
        wd.relative_to(repo_root)
        raise SystemExit(
            f"REFUSING to write inside the repo root: {wd} is inside {repo_root}.\n"
            "The engine refuses this too — workdirs must live outside the git tree."
        )
    except ValueError:
        pass  # Not under repo root — fine.


def mark_tutorial_all_complete(
    workdir: Path, *, player_id: str, npc_wins: int = 3
) -> dict:
    """Seed the tutorial as claimed and grant first_combat_done via NPC wins.

    Returns a dict summary of what changed. Idempotent: running twice is a
    no-op because we only union new ids into claimed_quests.
    """
    _refuse_if_prod_workdir(workdir)
    if not workdir.exists():
        raise SystemExit(f"workdir does not exist: {workdir}")

    changed: dict = {"workdir": str(workdir), "player_id": player_id}

    # 1) players.json — claimed_quests list.
    players_path = workdir / "players.json"
    players_doc = _read_json(players_path, {"schema": "players_v1", "players": {}})
    if not isinstance(players_doc, dict):
        players_doc = {"schema": "players_v1", "players": {}}
    players_doc.setdefault("schema", "players_v1")
    pm = players_doc.setdefault("players", {})
    if not isinstance(pm, dict):
        pm = {}
        players_doc["players"] = pm
    prec = pm.setdefault(str(player_id), {})
    if not isinstance(prec, dict):
        prec = {}
        pm[str(player_id)] = prec
    cq = prec.get("claimed_quests")
    if not isinstance(cq, list):
        cq = []
    before = set(str(x) for x in cq if isinstance(x, (str, int)))
    after = sorted(before | set(TUTORIAL_QUEST_IDS))
    prec["claimed_quests"] = after
    added = sorted(set(after) - before)
    changed["claimed_quests_added"] = added
    _write_json(players_path, players_doc)

    # 2) player_stats.json — npc_tier1_wins counter.
    stats_path = workdir / "player_stats.json"
    stats_doc = _read_json(stats_path, {"schema": "player_stats_v1", "players": {}})
    if not isinstance(stats_doc, dict):
        stats_doc = {"schema": "player_stats_v1", "players": {}}
    stats_doc.setdefault("schema", "player_stats_v1")
    sm = stats_doc.setdefault("players", {})
    if not isinstance(sm, dict):
        sm = {}
        stats_doc["players"] = sm
    srec = sm.setdefault(str(player_id), {})
    if not isinstance(srec, dict):
        srec = {}
        sm[str(player_id)] = srec
    prev_wins = int(srec.get("npc_tier1_wins") or 0)
    new_wins = max(prev_wins, int(npc_wins))
    srec["npc_tier1_wins"] = new_wins
    changed["npc_tier1_wins"] = {"before": prev_wins, "after": new_wins}
    _write_json(stats_path, stats_doc)

    return changed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="tools.dev_jump_quest_state",
        description="Dev-only: fast-forward a test workdir past the 19-quest tutorial.",
    )
    ap.add_argument("--workdir", required=True, help="Path to the game workdir (outside repo).")
    ap.add_argument("--player-id", required=True, help="Player id to seed (e.g. guest_00007).")
    ap.add_argument(
        "--to-questline",
        default="depths_v1",
        choices=("depths_v1",),
        help="Target questline to unlock (currently only depths_v1 is supported).",
    )
    ap.add_argument(
        "--npc-wins",
        type=int,
        default=3,
        help="Set npc_tier1_wins to at least this many (default 3, enough for d_depths_ii_win_three_raids).",
    )
    args = ap.parse_args(argv)

    wd = Path(args.workdir).resolve()
    changed = mark_tutorial_all_complete(
        wd, player_id=str(args.player_id), npc_wins=int(args.npc_wins),
    )
    print(json.dumps(changed, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
