from __future__ import annotations

import argparse
import json
from pathlib import Path

from game.mvp.market import reconcile_trade_journal, LOCK_TTL_TICKS


def _read_json(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] tools swallowed exception', str(e))
        return default


def _write_json(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def unlock_stale_market_locks(workdir: str) -> int:
    wd = Path(workdir)
    mpath = wd / "market.json"
    wpath = wd / "world.json"
    w = _read_json(wpath, {"tick": 0})
    cur_tick = int(w.get("tick") or 0) if isinstance(w, dict) else 0
    m = _read_json(mpath, {"schema": "market_v0", "seq": 1, "offers": {}})
    offers = (m.get("offers") or {}) if isinstance(m, dict) else {}
    if not isinstance(offers, dict):
        return 0
    changed = 0
    for oid, off in offers.items():
        if not isinstance(off, dict):
            continue
        if off.get("status") != "LOCKED":
            continue
        lt = int(off.get("locked_tick") or 0)
        if cur_tick - lt > int(LOCK_TTL_TICKS):
            off["status"] = "OPEN"
            off.pop("locked_by", None)
            off.pop("locked_tick", None)
            off.pop("client_tx_id", None)
            changed += 1
    if changed:
        _write_json(mpath, m)
    return changed


def rebuild_leaderboard(workdir: str) -> None:
    wd = Path(workdir)
    players = _read_json(wd / "players.json", {"players": {}})
    villages = _read_json(wd / "villages.json", {"villages": {}})
    stats = _read_json(wd / "player_stats.json", {"players": {}})

    pm = (players.get("players") or {}) if isinstance(players, dict) else {}
    vm = (villages.get("villages") or {}) if isinstance(villages, dict) else {}
    sm = (stats.get("players") or {}) if isinstance(stats, dict) else {}

    items = []
    for pid, prec in pm.items():
        if not isinstance(prec, dict):
            continue
        vid = str(prec.get("village_id") or "")
        v = vm.get(vid) if isinstance(vm, dict) else None
        bsum = 0
        if isinstance(v, dict):
            b = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
            for _, lv in (b or {}).items():
                try:
                    bsum += int(lv or 0)
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                    print('[OPS_WARN] tools swallowed exception', str(e))
                    pass
        srec = sm.get(str(pid)) if isinstance(sm, dict) else None
        loot_total = int((srec or {}).get("total_loot") or 0) if isinstance(srec, dict) else 0
        wins_npc = int((srec or {}).get("wins") or 0) if isinstance(srec, dict) else 0
        score_total = int(loot_total) + int(wins_npc) * 10 + int(bsum)
        items.append({
            "player_id": str(pid),
            "name": (prec.get("name") or prec.get("nickname") or ""),
            "score_total": int(score_total),
            "loot_total": int(loot_total),
            "wins_npc": int(wins_npc),
            "build_sum": int(bsum),
        })
    items.sort(key=lambda r: int(r.get("score_total") or 0), reverse=True)
    _write_json(wd / "leaderboard.json", {"schema": "leaderboard_v2", "items": items})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    args = ap.parse_args()
    wd = str(args.workdir)

    reconcile_trade_journal(wd)
    unlocked = unlock_stale_market_locks(wd)
    rebuild_leaderboard(wd)

    print(json.dumps({"ok": True, "unlocked": int(unlocked)}, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
