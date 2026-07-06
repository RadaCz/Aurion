from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps
from game.mvp.ui_reasons_v1 import render_reason


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("WHY_FEED_READ_JSON_FAILED") from e
    return obj if isinstance(obj, dict) else {}


def load_ux_config(workdir: str) -> Dict[str, Any]:
    wd = Path(workdir)
    p = wd / "ux_config.json"
    if not p.exists():
        return {}
    cfg = _read_json(p)
    if not isinstance(cfg, dict):
        return {}
    schema = str(cfg.get("schema") or "")
    if schema and schema != "ux_config_v1":
        return {}
    return cfg


def _enabled(cfg: Dict[str, Any], key: str) -> bool:
    enable = cfg.get("enable")
    if not isinstance(enable, dict):
        return False
    return bool(enable.get(str(key), False))


def _append_jsonl(path: Path, entry: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        line = canonical_dumps(entry).rstrip("\n") + "\n"
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        line = json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n"
    try:
        with path.open("a", encoding="utf-8") as f:
            f.write(line)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("WHY_FEED_WRITE_FAILED") from e


def emit_for_applied_events(workdir: str, *, tick: int, applied_events: List[Dict[str, Any]]) -> None:
    cfg = load_ux_config(workdir)
    if not _enabled(cfg, "why_feed"):
        return

    repo_root = Path(__file__).resolve().parents[2]
    do_render = _enabled(cfg, "reason_render")

    outp = Path(workdir) / "ui" / "why_feed.jsonl"
    seq = 0

    for rec in applied_events:
        if not isinstance(rec, dict):
            continue
        et = str(rec.get("type") or "")
        payload = rec.get("payload") if isinstance(rec.get("payload"), dict) else {}
        if not isinstance(payload, dict):
            payload = {}

        if et == "COMMAND_REJECTED":
            pid = str(payload.get("player_id") or "")
            reason = str(payload.get("reason") or "")
            if not pid or not reason:
                continue
            msg = render_reason(repo_root, reason) if do_render else reason
            entry = {
                "schema": "why_feed_entry_v1",
                "tick": int(tick),
                "seq": int(seq),
                "player_id": pid,
                "kind": "COMMAND_REJECTED",
                "reason": reason,
                "message": msg,
                "detail": {
                    "command_type": str(payload.get("command_type") or ""),
                    "command_id": str(payload.get("command_id") or ""),
                },
            }
            if "detail" in payload:
                entry["detail"]["detail"] = str(payload.get("detail") or "")
            _append_jsonl(outp, entry)
            seq += 1
            continue

        if et == "QUEST_REWARD_CLAIMED":
            pid = str(payload.get("player_id") or "")
            if not pid:
                continue
            qid = str(payload.get("quest_id") or "")
            reward = payload.get("reward") if isinstance(payload.get("reward"), dict) else {}
            entry = {
                "schema": "why_feed_entry_v1",
                "tick": int(tick),
                "seq": int(seq),
                "player_id": pid,
                "kind": "QUEST_REWARD_CLAIMED",
                "reason": "QUEST_REWARD_CLAIMED",
                "message": f"Quest reward claimed: {qid}" if qid else "Quest reward claimed",
                "detail": {
                    "quest_id": qid,
                    "reward": {str(k): int(reward.get(k) or 0) for k in sorted(reward.keys(), key=lambda x: str(x))} if isinstance(reward, dict) else {},
                },
            }
            _append_jsonl(outp, entry)
            seq += 1
            continue

        if et == "EXPEDITION_ARRIVED":
            pid = str(payload.get("player_id") or payload.get("owner_id") or "")
            if not pid:
                continue
            exp_id = str(payload.get("expedition_id") or "")
            reason = "EXPEDITION_ARRIVED"
            msg = "Expedition ready" if not exp_id else f"Expedition ready: {exp_id}"
            entry = {
                "schema": "why_feed_entry_v1",
                "tick": int(tick),
                "seq": int(seq),
                "player_id": pid,
                "kind": "EXPEDITION_ARRIVED",
                "reason": reason,
                "message": msg,
                "detail": {str(k): payload[k] for k in sorted(payload.keys(), key=lambda x: str(x))},
            }
            _append_jsonl(outp, entry)
            seq += 1
            continue

        if et == "EXPEDITION_SENT":
            pid = str(payload.get("player_id") or "")
            if not pid:
                continue
            exp_id = str(payload.get("expedition_id") or "")
            at = payload.get("arrive_tick")
            reason = "EXPEDITION_SENT"
            msg = "Expedition sent" if not exp_id else f"Expedition sent: {exp_id}"
            entry = {
                "schema": "why_feed_entry_v1",
                "tick": int(tick),
                "seq": int(seq),
                "player_id": pid,
                "kind": "EXPEDITION_SENT",
                "reason": reason,
                "message": msg,
                "detail": {"expedition_id": exp_id, "arrive_tick": at},
            }
            _append_jsonl(outp, entry)
            seq += 1
            continue

        if et == "STARVATION":
            pid = str(payload.get("player_id") or payload.get("owner_id") or "")
            if not pid:
                continue
            reason = "STARVATION"
            msg = render_reason(repo_root, reason) if do_render else reason
            entry = {
                "schema": "why_feed_entry_v1",
                "tick": int(tick),
                "seq": int(seq),
                "player_id": pid,
                "kind": "STARVATION",
                "reason": reason,
                "message": msg,
                "detail": {str(k): payload[k] for k in sorted(payload.keys(), key=lambda x: str(x))},
            }
            _append_jsonl(outp, entry)
            seq += 1
            continue

        if et == "BATTLE_RESOLVED":
            pid = str(payload.get("attacker_id") or payload.get("player_id") or "")
            if not pid:
                continue
            winner = str(payload.get("winner") or "")
            won = winner == "ATTACKER" or winner == pid
            target = str(payload.get("to_village_id") or payload.get("to") or "")
            loot = payload.get("loot") if isinstance(payload.get("loot"), dict) else {}
            loot_txt = ", ".join(f"{int(v)} {k}" for k, v in sorted(loot.items()) if int(v or 0) > 0)
            msg = f"Combat {'won' if won else 'lost'} at {target}" + (f" — loot {loot_txt}" if loot_txt else "")
            entry = {
                "schema": "why_feed_entry_v1",
                "tick": int(tick),
                "seq": int(seq),
                "player_id": pid,
                "kind": "COMBAT_OUTCOME",
                "reason": "BATTLE_RESOLVED",
                "message": msg,
                "detail": {
                    "winner": winner,
                    "target": target,
                    "loot": loot,
                    "combat_outcome": {
                        "verdict": "Victory" if won else "Defeat",
                        "headline": msg,
                    },
                },
            }
            _append_jsonl(outp, entry)
            seq += 1
            continue


def build_season_replay_bundle(workdir: str, *, season_id: str, end_tick: int) -> Dict[str, Any]:
    wd = Path(workdir)
    world = _read_json(wd / "world.json") if (wd / "world.json").exists() else {}
    seed = world.get("seed", 1)
    epoch_id = int(world.get("epoch_id", 1) or 1)
    epoch_ruleset_id = str(world.get("epoch_ruleset_id", "base_v1"))

    cmds_path = wd / "commands.jsonl"
    cmds: List[Dict[str, Any]] = []
    if cmds_path.exists():
        for ln in cmds_path.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            try:
                obj = json.loads(ln)
            except (ValueError, TypeError, json.JSONDecodeError) as e:
                raise AssertionError("REPLAY_BUNDLE_COMMAND_PARSE_FAILED") from e
            if not isinstance(obj, dict):
                continue
            try:
                t = int(obj.get("tick", 0) or 0)
            except (ValueError, TypeError):
                t = 0
            if t <= int(end_tick):
                cmds.append(obj)

    def _ck(c: Dict[str, Any]) -> tuple:
        try:
            t = int(c.get("tick", 0) or 0)
        except (ValueError, TypeError):
            t = 0
        return (t, str(c.get("id") or ""), str(c.get("client_request_id") or ""))

    cmds_sorted = sorted(cmds, key=_ck)

    return {
        "schema": "season_replay_bundle_v1",
        "season_id": str(season_id),
        "end_tick": int(end_tick),
        "seed": seed,
        "epoch_id": int(epoch_id),
        "epoch_ruleset_id": epoch_ruleset_id,
        "commands": cmds_sorted,
    }


def write_season_replay_bundle(workdir: str, *, season_id: str, end_tick: int) -> Optional[str]:
    cfg = load_ux_config(workdir)
    if not _enabled(cfg, "season_replay_bundle"):
        return None

    wd = Path(workdir)
    out_dir = wd / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"season_replay_bundle_{season_id}_v1.json"
    bundle = build_season_replay_bundle(workdir, season_id=str(season_id), end_tick=int(end_tick))

    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    try:
        tmp.write_text(canonical_dumps(bundle), encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("REPLAY_BUNDLE_WRITE_FAILED") from e
    tmp.replace(out_path)
    return str(out_path.name)
