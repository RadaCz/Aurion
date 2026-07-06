from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

# Ensure repo root is on sys.path when running as a script (pytest/subprocess, ops usage).
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from typing import Any, Dict, List
import zipfile

from aurion_core.canonical_json import canonical_dumps
from game.mvp.world_config import load_world_config
from game.mvp.season_v1 import write_season_end_export, apply_season_rewards


def _read_json(p: Path) -> Dict[str, Any]:
    if not p.exists():
        raise FileNotFoundError(str(p))
    obj = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise TypeError(f"Expected JSON object in {p}")
    return obj


def _write_canonical_json(p: Path, obj: Dict[str, Any]) -> None:
    # canonical_dumps is deterministic; keep IO simple (repo already uses canonical writers elsewhere)
    p.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")


def _leaderboard_top10(wd: Path) -> List[Dict[str, Any]]:
    """Best-effort top10 extraction. Never raises."""
    try:
        lb_path = wd / "leaderboard.json"
        if not lb_path.exists():
            return []
        lb = _read_json(lb_path)
        items = lb.get("items") if isinstance(lb, dict) else None
        if isinstance(items, list):
            # assume already sorted
            top10 = []
            for row in items[:10]:
                if isinstance(row, dict):
                    top10.append(row)
            return top10
        if isinstance(items, dict):
            rows: List[Dict[str, Any]] = []
            for pid, row in items.items():
                if isinstance(row, dict):
                    rows.append({"player_id": str(pid), **row})
            rows.sort(key=lambda r: (-int(r.get("score") or 0), str(r.get("player_id") or "")))
            return rows[:10]
        return []
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] tools swallowed exception', str(e))
        return []


def _next_season_id(cur: str) -> str:
    s = str(cur or "S1")
    if s.startswith("S") and s[1:].isdigit():
        return f"S{int(s[1:]) + 1}"
    return f"{s}_next"

def _reset_state(wd: Path, cfg: Dict[str, Any]) -> Dict[str, Any]:
    reset_cfg = ((cfg.get("season") or {}) if isinstance(cfg, dict) else {}).get("reset_fields")
    if not isinstance(reset_cfg, dict):
        reset_cfg = {}
    v_reset = reset_cfg.get("villages") if isinstance(reset_cfg.get("villages"), list) else []
    p_reset = reset_cfg.get("players") if isinstance(reset_cfg.get("players"), list) else []
    h_reset = reset_cfg.get("heroes") if isinstance(reset_cfg.get("heroes"), list) else []
    w_reset = reset_cfg.get("world") if isinstance(reset_cfg.get("world"), list) else []

    def _reset_village(v: Dict[str, Any]) -> None:
        if "resources" in v_reset:
            v["resources"] = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
        if "troops" in v_reset:
            v["troops"] = {"militia": 0, "archer": 0}
        if "troops_locked" in v_reset:
            v["troops_locked"] = {"militia": 0, "archer": 0}
        if "build_queue" in v_reset:
            v["build_queue"] = []
        if "train_queue" in v_reset:
            v["train_queue"] = []
        if "storage_bonus" in v_reset:
            v["storage_bonus"] = 0

    def _reset_player(p: Dict[str, Any]) -> None:
        if "score_bonus" in p_reset:
            p["score_bonus"] = 0
        if "claimed_quests" in p_reset:
            p["claimed_quests"] = []

    def _reset_hero(h: Dict[str, Any]) -> None:
        if "fatigue" in h_reset:
            h["fatigue"] = 0
        if "wounds" in h_reset:
            h["wounds"] = 0

    # villages
    vpath = wd / "villages.json"
    if vpath.exists():
        vdoc = _read_json(vpath)
        vmap = vdoc.get("villages") if isinstance(vdoc, dict) else {}
        if isinstance(vmap, dict):
            for v in vmap.values():
                if isinstance(v, dict):
                    _reset_village(v)
            _write_canonical_json(vpath, vdoc)

    # players
    ppath = wd / "players.json"
    if ppath.exists():
        pdoc = _read_json(ppath)
        pmap = pdoc.get("players") if isinstance(pdoc, dict) else {}
        if isinstance(pmap, dict):
            for p in pmap.values():
                if isinstance(p, dict):
                    _reset_player(p)
            _write_canonical_json(ppath, pdoc)

    # heroes
    hpath = wd / "heroes.json"
    if hpath.exists():
        hdoc = _read_json(hpath)
        items = hdoc.get("items") if isinstance(hdoc, dict) else None
        if isinstance(items, list):
            for h in items:
                if isinstance(h, dict):
                    _reset_hero(h)
            _write_canonical_json(hpath, hdoc)

    # world
    wpath = wd / "world.json"
    wdoc = _read_json(wpath)
    if isinstance(wdoc, dict):
        if "frozen" in w_reset:
            wdoc.pop("frozen", None)
            wdoc.pop("freeze_reason", None)
            wdoc.pop("freeze_tick", None)
        season = wdoc.get("season") if isinstance(wdoc.get("season"), dict) else {}
        if "season_id" in w_reset:
            season["season_id"] = _next_season_id(str(season.get("season_id") or "S1"))
        if "start_tick" in w_reset:
            season["start_tick"] = int(wdoc.get("tick") or 0) + 1
        wdoc["season"] = season
        _write_canonical_json(wpath, wdoc)

    return {"reset_fields": reset_cfg}


def season_rollover(workdir: Path, *, apply: bool, dry_run: bool, reset: bool) -> Dict[str, Any]:
    wd = workdir.resolve()
    world_path = wd / "world.json"
    world = _read_json(world_path)

    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    season_id = str((season or {}).get("season_id") or "S?")
    start_tick = int((season or {}).get("start_tick") or 0)
    length_ticks = int((season or {}).get("length_ticks") or 0)
    tick = int(world.get("tick") or 0)

    end_tick = start_tick + length_ticks if length_ticks > 0 else None
    already_frozen = bool(world.get("frozen"))

    report: Dict[str, Any] = {
        "schema": "season_rollover_v1",
        "workdir": str(wd),
        "season_id": season_id,
        "tick": tick,
        "start_tick": start_tick,
        "length_ticks": length_ticks,
        "end_tick": end_tick,
        "already_frozen": already_frozen,
        "will_freeze": bool(apply) and (not already_frozen),
        "freeze_reason": "season_end" if apply else "dry_run",
    }

    # include leaderboard preview in both dry-run and apply outputs
    report["leaderboard_top10"] = _leaderboard_top10(wd)

    if apply and not already_frozen:
        world["frozen"] = True
        world["freeze_reason"] = "season_end"
        world["freeze_tick"] = int(tick)
        _write_canonical_json(world_path, world)

        repdir = wd / "reports"
        repdir.mkdir(parents=True, exist_ok=True)
        rep_path = repdir / f"season_end_{season_id}.json"
        _write_canonical_json(
            rep_path,
            {
                "schema": "season_end_report_v1",
                "season_id": season_id,
                "tick": tick,
                "start_tick": start_tick,
                "end_tick": end_tick,
                "freeze_reason": "season_end",
                "leaderboard_top10": report["leaderboard_top10"],
            },
        )
        report["report_path"] = str(rep_path)
        # Archive truth files
        arch_dir = wd / "archives"
        arch_dir.mkdir(parents=True, exist_ok=True)
        zip_path = arch_dir / f"season_{season_id}.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(wd.iterdir(), key=lambda p: p.as_posix()):
                if p.is_file() and p.name.endswith((".json", ".jsonl")):
                    zf.write(p, arcname=p.name)
        report["archive_path"] = str(zip_path)
        # archive export (deterministic)
        try:
            write_season_end_export(str(wd))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            print('[OPS_WARN] tools swallowed exception', str(e))
            pass
        try:
            apply_season_rewards(str(wd))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            print('[OPS_WARN] tools swallowed exception', str(e))
            pass
        if reset:
            report["reset"] = _reset_state(wd, load_world_config(str(wd)))

    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True, help="workdir path (must contain world.json)")
    ap.add_argument("--dry-run", action="store_true", help="read-only report (no writes)")
    ap.add_argument("--apply", action="store_true", help="apply: set world.frozen=true and write season_end report")
    ap.add_argument("--reset", action="store_true", help="reset allowed fields after apply (uses world_config season.reset_fields)")
    args = ap.parse_args(argv)

    # allow both; apply wins (still prints report)
    report = season_rollover(Path(args.workdir), apply=bool(args.apply), dry_run=bool(args.dry_run), reset=bool(args.reset))
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
