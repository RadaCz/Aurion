"""Ops moderation CLI (file-based).

Commands:
  lock_player <pid>
  unlock_player <pid>
  rename_player <pid> <new_name>
  hide_offer <offer_id>
  wipe_player <pid>

Usage:
  python tools/moderation.py --workdir /path/to/workdir lock_player alice
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from tools.moderation_tools import hide_offer, lock_player, rename_player


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        return default


def _write_json_atomic(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding='utf-8')
    tmp.replace(p)


def wipe_player(workdir: str, player_id: str) -> None:
    """Best-effort wipe of a player from a workdir.

    Removes:
      - players.json entry
      - owned villages from villages.json + occupied_tiles.json
      - member_of reference (alliances.json)
      - market offers created by player (set HIDDEN)

    This is intentionally conservative: it does not rewrite historical reports/events.
    """
    wd = Path(workdir)
    pid = str(player_id)

    # players.json
    pdoc = _read_json(wd / 'players.json', {'schema': 'players_v0', 'players': {}})
    pm = pdoc.get('players') if isinstance(pdoc, dict) else None
    if isinstance(pm, dict) and pid in pm:
        pm.pop(pid, None)
        pdoc['players'] = pm
        _write_json_atomic(wd / 'players.json', pdoc)

    # villages.json
    vdoc = _read_json(wd / 'villages.json', {'schema': 'villages_v0', 'villages': {}})
    vmap = vdoc.get('villages') if isinstance(vdoc, dict) else None
    removed_vids = []
    if isinstance(vmap, dict):
        for vid, vv in list(vmap.items()):
            if isinstance(vv, dict) and str(vv.get('owner_id') or '') == pid:
                removed_vids.append(str(vid))
                vmap.pop(vid, None)
        vdoc['villages'] = vmap
        _write_json_atomic(wd / 'villages.json', vdoc)

    # occupied_tiles.json (best effort)
    odoc = _read_json(wd / 'occupied_tiles.json', {'schema': 'occupancy_v1', 'occupied': {}})
    occ = odoc.get('occupied') if isinstance(odoc, dict) else None
    if isinstance(occ, dict) and removed_vids:
        for k, v in list(occ.items()):
            if str(v) in removed_vids:
                occ.pop(k, None)
        odoc['occupied'] = occ
        _write_json_atomic(wd / 'occupied_tiles.json', odoc)

    # alliances.json
    adoc = _read_json(wd / 'alliances.json', {'schema': 'alliances_v0', 'alliances': {}, 'member_of': {}})
    mo = adoc.get('member_of') if isinstance(adoc, dict) else None
    if isinstance(mo, dict) and pid in mo:
        tag = str(mo.get(pid) or '')
        mo.pop(pid, None)
        adoc['member_of'] = mo
        als = adoc.get('alliances') if isinstance(adoc.get('alliances'), dict) else {}
        if tag and isinstance(als.get(tag), dict):
            mem = als[tag].get('members') if isinstance(als[tag].get('members'), list) else []
            als[tag]['members'] = [x for x in mem if str(x) != pid]
            adoc['alliances'] = als
        _write_json_atomic(wd / 'alliances.json', adoc)

    # market.json: hide offers created by pid
    mdoc = _read_json(wd / 'market.json', {'schema': 'market_v0', 'seq': 1, 'offers': {}})
    offers = mdoc.get('offers') if isinstance(mdoc, dict) else None
    changed = False
    if isinstance(offers, dict):
        for oid, off in offers.items():
            if isinstance(off, dict) and str(off.get('creator_id') or '') == pid and str(off.get('status') or '') == 'OPEN':
                off['status'] = 'HIDDEN'
                offers[oid] = off
                changed = True
    if changed:
        mdoc['offers'] = offers
        _write_json_atomic(wd / 'market.json', mdoc)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--workdir', required=True)
    ap.add_argument('cmd', choices=['lock_player', 'unlock_player', 'rename_player', 'hide_offer', 'wipe_player'])
    ap.add_argument('a1')
    ap.add_argument('a2', nargs='?')
    args = ap.parse_args()

    wd = str(args.workdir)
    if args.cmd == 'lock_player':
        lock_player(wd, args.a1, True)
    elif args.cmd == 'unlock_player':
        lock_player(wd, args.a1, False)
    elif args.cmd == 'rename_player':
        if args.a2 is None:
            raise SystemExit('missing_name')
        rename_player(wd, args.a1, args.a2)
    elif args.cmd == 'hide_offer':
        hide_offer(wd, args.a1)
    elif args.cmd == 'wipe_player':
        wipe_player(wd, args.a1)

    print('ok')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
