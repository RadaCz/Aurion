from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple


def _activity_path(workdir: str) -> Path:
    return Path(workdir) / "activity_events.jsonl"


def daily_window(day: int, *, day_len: int = 1000) -> Tuple[int, int]:
    """Inclusive tick window for a day index: [day*day_len, (day+1)*day_len-1]."""
    dl = max(1, int(day_len))
    d = int(day)
    start = d * dl
    end = (d + 1) * dl - 1
    return int(start), int(end)


def _load_tail_lines(p: Path, *, max_lines: int = 20000) -> List[str]:
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return []
    if max_lines > 0 and len(lines) > int(max_lines):
        lines = lines[-int(max_lines):]
    return lines


def _matches_player(ev: Dict[str, Any], pid: str) -> bool:
    if str(ev.get("player_id") or "") == pid:
        return True
    tg = ev.get("targets")
    if isinstance(tg, list) and any(str(x) == pid for x in tg):
        return True
    return False


def daily_done_from_activity(
    workdir: str,
    *,
    player_id: str,
    day: int,
    kind: str,
    day_len: int = 1000,
) -> bool:
    """Evaluate daily quest completion using activity_events.jsonl.

    Fixes the design bug where cumulative counters make future dailies permanently DONE.

    Supported kinds:
      - npc_tier1: npc_reward_applied with payload {tier:1, win:true}
      - create_offer: market_offer_created
      - accept_offer: market_offer_taken
    """
    pid = str(player_id or "").strip()
    if not pid:
        return False

    start, end = daily_window(int(day), day_len=int(day_len))
    want = str(kind or "").strip()

    p = _activity_path(workdir)
    if not p.exists():
        return False

    # Determine required event type(s)
    if want == "npc_tier1":
        want_types = {"npc_reward_applied"}
    elif want == "create_offer":
        want_types = {"market_offer_created"}
    elif want == "accept_offer":
        want_types = {"market_offer_taken"}
    else:
        return False

    lines = _load_tail_lines(p, max_lines=20000)

    # Scan newest -> oldest so we can short-circuit.
    for line in reversed(lines):
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("DAILY_QUESTS_EVENT_PARSE_FAILED") from e
        if not isinstance(ev, dict):
            continue

        try:
            t = int(ev.get("tick") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            t = 0

        if t > end:
            continue
        if t < start:
            # we are going backwards; once below start we can stop
            break

        if not _matches_player(ev, pid):
            continue

        if str(ev.get("type") or "") not in want_types:
            continue

        if want == "npc_tier1":
            if str(ev.get("player_id") or "") != pid:
                continue
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            try:
                tier = int(payload.get("tier") or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                tier = 0
            win = bool(payload.get("win"))
            if win and tier == 1:
                return True
        else:
            return True

    return False
