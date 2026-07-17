from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

def _read_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))

def _list_reports(reports_dir: Path, *, player_id: Optional[str] = None, owned_villages: Optional[Set[str]] = None) -> List[Dict[str, Any]]:
    if not reports_dir.exists():
        return []
    out: List[Dict[str, Any]] = []
    for p in sorted(reports_dir.glob("*.json")):
        try:
            d = _read_json(p)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            d = None
        item = {
            "file": p.name,
            "schema": (d.get("schema") if isinstance(d, dict) else None),
            "tick": (d.get("tick") if isinstance(d, dict) else None),
        }
        if player_id and isinstance(d, dict):
            atk = d.get("attacker_id")
            frm = d.get("from")
            to = d.get("to")
            if atk == player_id:
                out.append(item)
                continue
            if owned_villages and ((frm in owned_villages) or (to in owned_villages)):
                out.append(item)
                continue
            # otherwise skip
            continue
        out.append(item)
    return out

def main() -> int:
    ap = argparse.ArgumentParser(description="List or show game reports in a workdir.")
    ap.add_argument("workdir", help="game workdir root")
    ap.add_argument("--list", action="store_true", help="list reports")
    ap.add_argument("--show", help="show a report filename (e.g. battle_<id>.json)")
    ap.add_argument("--player", help="filter list to reports relevant to player_id (attacker_id or owned villages)")
    args = ap.parse_args()

    wd = Path(args.workdir)
    rdir = wd / "reports"

    if args.show:
        p = rdir / args.show
        print(p.read_text(encoding="utf-8"))
        return 0

    owned: Set[str] = set()
    if args.player:
        try:
            villages = _read_json(wd / "villages.json")
            if isinstance(villages, dict):
                for vid, v in sorted((villages.get("villages") or {}).items()):
                    if isinstance(v, dict) and v.get("owner_id") == args.player:
                        owned.add(vid)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            owned = set()

    items = _list_reports(rdir, player_id=args.player, owned_villages=owned)
    print(json.dumps({"status": "ok", "count": len(items), "reports": items}, indent=2, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())


def list_reports_for_player(workdir: str, player_id: str):
    import json
    wd = Path(workdir)
    rd = wd / "reports"
    if not rd.exists():
        return []

    # Determine villages owned by player (for defender-side battle reports).
    owned = set()
    try:
        vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
        vmap = vdoc.get("villages") if isinstance(vdoc, dict) else {}
        if isinstance(vmap, dict):
            for vid, vv in vmap.items():
                if isinstance(vv, dict) and str(vv.get("owner_id") or "") == str(player_id):
                    owned.add(str(vid))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        owned = set()

    # CONTRACT-11 (2026-07-17): this used to json-load EVERY report file on
    # every call — the second half of the aged-world /status collapse. The
    # filter now runs over the slim scan cache (one incremental disk pass
    # per directory change); the matching rules are unchanged.
    from game.mvp.reports_scan_cache_v1 import scan_reports

    out = []
    for name, r in scan_reports(str(wd)):
        schema = r.get("schema")
        if schema == "season_end_report_v0":
            out.append(name)
            continue
        # PvP / NPC battles
        if schema == "battle_report_v1":
            if str(r.get("attacker_id") or "") == str(player_id):
                out.append(name)
                continue
            if owned and ((r.get("from") in owned) or (r.get("to") in owned)):
                out.append(name)
                continue
        # Legacy alias (kept for compatibility)
        if schema == "report_v0" and str(r.get("attacker_id") or "") == str(player_id):
            out.append(name)
            continue

        if schema == "expedition_report_v0" and ((r.get("owner_id") == player_id) or (r.get("payload_player_id") == player_id)):
            out.append(name)
        elif schema == "scout_report_v0" and r.get("payload_player_id") == player_id:
            out.append(name)
        elif schema == "dungeon_report_v0" and r.get("payload_player_id") == player_id:
            out.append(name)

        elif schema == "build_report_v1" and str(r.get("owner_id") or "") == str(player_id):
            out.append(name)

        elif schema == "threat_report_v1" and str(r.get("player_id") or "") == str(player_id):
            out.append(name)
    return out


def read_report(workdir: str, report_id: str):
    import json
    wd = Path(workdir)
    p = wd/"reports"/report_id
    if not p.exists():
        return {"error":"report_not_found"}
    return json.loads(p.read_text(encoding="utf-8"))
