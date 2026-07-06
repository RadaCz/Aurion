"""Moderation & abuse tools (MVP, file-based).

No UI. Designed for operators on a live workdir snapshot.

Commands:
  rename_player --workdir WD --player_id PID --name "New Name"
  lock_player   --workdir WD --player_id PID
  unlock_player --workdir WD --player_id PID
  hide_offer    --workdir WD --offer_id OID

Notes:
- Writes are atomic per file (json.tmp -> replace).
- Deterministic: no timestamps; uses current world tick only when needed.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        return default


def _write_json_atomic(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(p)


def _normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", str(name or "").strip())


def rename_player(workdir: str, player_id: str, name: str) -> None:
    wd = Path(workdir)
    p = wd / "players.json"
    doc = _read_json(p, {"schema": "players_v0", "players": {}})
    pm = doc.get("players") if isinstance(doc, dict) else None
    if not isinstance(pm, dict) or str(player_id) not in pm or not isinstance(pm.get(str(player_id)), dict):
        raise SystemExit("unknown_player")
    nm = _normalize_name(name)
    if len(nm) < 2 or len(nm) > 20:
        raise SystemExit("bad_name_length")
    pm[str(player_id)]["name"] = nm
    pm[str(player_id)]["nickname"] = nm
    _write_json_atomic(p, doc)


def lock_player(workdir: str, player_id: str, locked: bool) -> None:
    wd = Path(workdir)
    p = wd / "players.json"
    doc = _read_json(p, {"schema": "players_v0", "players": {}})
    pm = doc.get("players") if isinstance(doc, dict) else None
    if not isinstance(pm, dict) or str(player_id) not in pm or not isinstance(pm.get(str(player_id)), dict):
        raise SystemExit("unknown_player")
    pm[str(player_id)]["admin_locked"] = bool(locked)
    _write_json_atomic(p, doc)


def hide_offer(workdir: str, offer_id: str) -> None:
    wd = Path(workdir)
    p = wd / "market.json"
    doc = _read_json(p, {"schema": "market_v0", "seq": 1, "offers": {}})
    offers = doc.get("offers") if isinstance(doc, dict) else None
    if not isinstance(offers, dict) or str(offer_id) not in offers or not isinstance(offers.get(str(offer_id)), dict):
        raise SystemExit("offer_not_found")
    offers[str(offer_id)]["status"] = "HIDDEN"
    _write_json_atomic(p, doc)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s1 = sub.add_parser("rename_player")
    s1.add_argument("--player_id", required=True)
    s1.add_argument("--name", required=True)

    s2 = sub.add_parser("lock_player")
    s2.add_argument("--player_id", required=True)

    s3 = sub.add_parser("unlock_player")
    s3.add_argument("--player_id", required=True)

    s4 = sub.add_parser("hide_offer")
    s4.add_argument("--offer_id", required=True)

    args = ap.parse_args()

    if args.cmd == "rename_player":
        rename_player(args.workdir, args.player_id, args.name)
    elif args.cmd == "lock_player":
        lock_player(args.workdir, args.player_id, True)
    elif args.cmd == "unlock_player":
        lock_player(args.workdir, args.player_id, False)
    elif args.cmd == "hide_offer":
        hide_offer(args.workdir, args.offer_id)
    else:
        raise SystemExit("unknown_cmd")

    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
