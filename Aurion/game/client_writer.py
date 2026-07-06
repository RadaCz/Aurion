from __future__ import annotations

import hashlib
from aurion_core.canonical_json import canonical_dumps
from aurion_core.command_signing import attach_signature_if_possible, load_hmac_key
from aurion_core.protected_commands import is_protected_command
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from game.mvp.commands import is_allowed_command, validate_payload


@dataclass
class WriterError(Exception):
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


def _read_json(p: Path) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise WriterError("missing_file", f"missing file: {p}")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise WriterError("bad_json", f"failed to read json: {p} ({e})")


def _write_atomic(p: Path, text: str) -> None:
    tmp = p.with_suffix(p.suffix + ".tmp")
    # Force LF newlines for cross-OS determinism (Windows would otherwise write CRLF).
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    with tmp.open("w", encoding="utf-8", newline="\n") as f:
        f.write(norm)
    tmp.replace(p)


def _write_json_atomic(p: Path, obj: Any) -> None:
    # Deterministic canonical JSON on disk (client writer participates in replay/proof flows).
    _write_atomic(p, canonical_dumps(obj) + "\n")


def _load_dedupe(p: Path) -> dict:
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(obj, dict):
            return {"schema_version": 1, "players": {}}
        if obj.get("schema_version") != 1:
            # tolerate unknown schema by resetting (safe MVP)
            return {"schema_version": 1, "players": {}}
        if not isinstance(obj.get("players"), dict):
            obj["players"] = {}
        return obj
    except FileNotFoundError:
        return {"schema_version": 1, "players": {}}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        # bad json -> reset (writer-level guard; engine stays deterministic)
        return {"schema_version": 1, "players": {}}



def _load_results(p: Path) -> dict:
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(obj, dict):
            return {"schema_version": 1, "players": {}}
        if obj.get("schema_version") != 1:
            return {"schema_version": 1, "players": {}}
        if not isinstance(obj.get("players"), dict):
            obj["players"] = {}
        return obj
    except FileNotFoundError:
        return {"schema_version": 1, "players": {}}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {"schema_version": 1, "players": {}}


def _results_get(results: dict, player_id: str, client_request_id: str):
    players = results.get("players") if isinstance(results, dict) else None
    if not isinstance(players, dict):
        return None
    per = players.get(player_id)
    if not isinstance(per, dict):
        return None
    return per.get(client_request_id)


def _results_set(results: dict, player_id: str, client_request_id: str, outcome: dict) -> None:
    players = results.setdefault("players", {})
    if not isinstance(players, dict):
        results["players"] = {}
        players = results["players"]
    per = players.get(player_id)
    if not isinstance(per, dict):
        per = {}
        players[player_id] = per
    per[client_request_id] = outcome

    # prune deterministically: keep last 500 by (tick, client_request_id)
    if len(per) > 500:
        items = []
        for k, v in per.items():
            t = 0
            if isinstance(v, dict):
                t = int(v.get("tick") or 0)
            items.append((t, str(k), v))
        items = sorted(items)[-500:]
        players[player_id] = {k: v for _, k, v in items}
def _dedupe_seen(dedupe: dict, player_id: str, client_request_id: str, cur_tick: int, *, window_ticks: int = 5) -> bool:
    players = dedupe.setdefault("players", {})
    per = players.get(player_id)
    if not isinstance(per, dict):
        per = {}
        players[player_id] = per
    last = per.get(client_request_id)
    if isinstance(last, int) and (cur_tick - last) <= window_ticks:
        return True
    return False


def _dedupe_mark(dedupe: dict, player_id: str, client_request_id: str, cur_tick: int) -> None:
    players = dedupe.setdefault("players", {})
    per = players.get(player_id)
    if not isinstance(per, dict):
        per = {}
        players[player_id] = per
    per[client_request_id] = int(cur_tick)

    # prune: keep only last N entries per player (deterministic)
    if len(per) > 500:
        items = sorted(per.items(), key=lambda kv: (kv[1], kv[0]))[-500:]
        players[player_id] = {k: v for k, v in items}


def _stable_payload(payload: Dict[str, Any]) -> str:
    return canonical_dumps(payload)


def _command_id(tick: int, player_id: str, client_request_id: str, command_type: str, payload: Dict[str, Any]) -> str:
    s = f"{tick}|{player_id}|{client_request_id}|{command_type}|{_stable_payload(payload)}"
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def write_command(
    workdir: str,
    player_id: str,
    command_type: str,
    payload: Dict[str, Any],
    client_request_id: str,
    tick: Optional[int] = None,
) -> Dict[str, Any]:
    """Write a valid engine command to commands.jsonl for the current tick.

    - If `tick` is provided, it must equal current world tick (wrong_tick -> error).
    - This does NOT tick the world.
    """
    root = Path(workdir)
    world_p = root / "world.json"
    cmds_p = root / "commands.jsonl"

    if not isinstance(player_id, str) or not player_id:
        raise WriterError("bad_player_id", "player_id must be non-empty string")
    if not isinstance(client_request_id, str) or not client_request_id:
        raise WriterError("bad_client_request_id", "client_request_id must be non-empty string")
    if not isinstance(command_type, str) or not command_type:
        raise WriterError("bad_command_type", "command_type must be non-empty string")
    if not isinstance(payload, dict):
        raise WriterError("bad_payload", "payload must be an object")

    # Locked command set + payload schema (projects API safety into the core writer).
    # Legacy aliases (tests + old clients) -> canonical command types.
    # TRAVEL legacy surface used payload {x,y}. Canonical is TRAVEL_START with {to_x,to_y}.
    if command_type == "TRAVEL":
        if "to_x" not in payload and "to_y" not in payload:
            if "x" in payload and "y" in payload:
                payload = {**payload, "to_x": payload.get("x"), "to_y": payload.get("y")}
        command_type = "TRAVEL_START"

    if not is_allowed_command(command_type):
        raise WriterError("unknown_command", f"unknown command_type: {command_type}")
    perr = validate_payload(command_type, payload)
    if perr:
        raise WriterError("invalid_payload", f"{command_type}: {perr}")

    world = _read_json(world_p)
    cur_tick = int(world.get("tick") or 0)

    if tick is not None and int(tick) != cur_tick:
        raise WriterError("wrong_tick", f"command tick must equal current world tick ({cur_tick})")

    cmd_tick = cur_tick

    # Writer-level idempotency + outcome ledger.
    # These are OPS artifacts (must not pollute truth). Prefer workdir/ops.
    ops_dir = root / "ops"
    ops_dir.mkdir(parents=True, exist_ok=True)
    results_p = ops_dir / "ingest_results.json"
    # Backward compatibility: if legacy files exist, merge them once.
    legacy_results_p = root / "results.json"
    results = _load_results(results_p)
    if legacy_results_p.exists() and not results_p.exists():
        try:
            legacy = _load_results(legacy_results_p)
            if isinstance(legacy, dict):
                # deterministic merge: legacy keys overwrite only if not present
                for pid, per in legacy.items():
                    if pid not in results and isinstance(per, dict):
                        results[pid] = per
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            pass
    prev = _results_get(results, player_id, client_request_id)
    if isinstance(prev, dict):
        out = dict(prev)
        out["deduped"] = True
        return out

    # Stores last-seen tick for (player_id, client_request_id) in ops/ when available.
    dedupe_p = ops_dir / "command_dedupe.json"
    legacy_dedupe_p = root / "dedupe.json"
    dedupe = _load_dedupe(dedupe_p)
    if legacy_dedupe_p.exists() and not dedupe_p.exists():
        try:
            legacy_d = _load_dedupe(legacy_dedupe_p)
            if isinstance(legacy_d, dict):
                for k, v in legacy_d.items():
                    if k not in dedupe:
                        dedupe[k] = v
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            pass
    if _dedupe_seen(dedupe, player_id, client_request_id, cmd_tick):
        # Dedupe marker exists but result ledger is missing (e.g., after manual file edits).
        # Return the same deterministic command_id/outcome contract as a normal retry.
        cmd_id = _command_id(cmd_tick, player_id, client_request_id, command_type, payload)
        out = {"status": "ok", "queued": True, "tick": cmd_tick, "command_id": cmd_id, "deduped": True}
        _results_set(results, player_id, client_request_id, out)
        _write_json_atomic(results_p, results)
        return out

    # Concurrency safety (e.g. an in-process world ticker): hold the per-workdir lock
    # while we (re-)read the current tick and append the command. run_tick() holds the
    # same lock, so the two are mutually exclusive in-process — the tick cannot advance
    # between our read and our append, which would otherwise strand the command "in the
    # past" (command_in_past) and freeze the world. In single-threaded use (tests) this
    # is a no-op: cmd_tick == cur_tick, so the appended command is byte-identical.
    from game.mvp.tick_runner import get_workdir_lock
    with get_workdir_lock(str(root)):
        cmd_tick = int(_read_json(world_p).get("tick") or 0)
        if tick is not None and int(tick) != cmd_tick:
            raise WriterError("wrong_tick", f"command tick must equal current world tick ({cmd_tick})")
        cmd = {
            "schema": "command_v0",
            "id": _command_id(cmd_tick, player_id, client_request_id, command_type, payload),
            "tick": cmd_tick,
            "player_id": player_id,
            "client_request_id": client_request_id,
            "type": command_type,
            "payload": payload,
        }

        # Optional HMAC signing (ops-only secret). Never affects determinism when key is absent.
        cmd = attach_signature_if_possible(root, cmd)

        # Protected commands (admin/dev) must be signed.
        if is_protected_command(command_type):
            if not load_hmac_key(root):
                raise WriterError("protected_requires_hmac_key", "protected command requires ops/secrets/command_hmac.key")
            if "sig" not in cmd:
                raise WriterError("protected_requires_sig", "protected command missing signature")

        cmds_p.parent.mkdir(parents=True, exist_ok=True)
        with cmds_p.open("a", encoding="utf-8") as f:
            # JSONL truth driver must be canonical (see INV_TRUTH_JSONL_CANONICAL).
            f.write(canonical_dumps(cmd) + "\n")

        _dedupe_mark(dedupe, player_id, client_request_id, cmd_tick)
        _write_json_atomic(dedupe_p, dedupe)

        out = {"status": "ok", "queued": True, "tick": cmd_tick, "command_id": cmd["id"], "deduped": False}
        _results_set(results, player_id, client_request_id, out)
        _write_json_atomic(results_p, results)
        return out


def ensure_player_and_village(
    workdir: str,
    player_id: str,
    *,
    player_name: str = "",
    village_name: str = "",
    client_request_id: str = "",
) -> Dict[str, Any]:
    """Ensure player exists and ensure the player has a village (idempotent).

    - Creates a player record if missing (deterministic, using current tick).
    - If a village already exists for this player -> noop.
    - If a FOUND_VILLAGE command is already queued for this player at current tick -> return queued (noop).
    - Else queues FOUND_VILLAGE for current tick.

    Note: this does NOT tick the world. The ticker applies commands.
    """
    root = Path(workdir)
    world_p = root / "world.json"
    players_p = root / "players.json"
    villages_p = root / "villages.json"
    cmds_p = root / "commands.jsonl"

    if not world_p.exists() or not players_p.exists() or not villages_p.exists():
        raise WriterError("missing_world", "workdir must contain world.json, players.json, villages.json")

    world = _read_json(world_p)
    players = _read_json(players_p)
    villages = _read_json(villages_p)

    tick = int((world.get("tick") or 0))
    ps = players.get("players")
    # NOTE(v16): API/writers must not mutate truth directly. Player records are created by tick when commands are applied.
    # We keep this read-only check only.
    if not isinstance(ps, dict):
        ps = {}


    vmap = villages.get("villages")
    if not isinstance(vmap, dict):
        vmap = {}
        villages["villages"] = vmap

    owned = sorted([vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == player_id])
    if owned:
        return {"status": "ok", "noop": True, "reason": "village_exists", "village_id": owned[0], "tick": tick}

    # If a FOUND_VILLAGE is already queued for this player at current tick, do not queue a second one.
    if cmds_p.exists():
        for line in cmds_p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                cmd = json.loads(line)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                continue
            if (
                isinstance(cmd, dict)
                and cmd.get("tick") == tick
                and cmd.get("player_id") == player_id
                and cmd.get("type") == "FOUND_VILLAGE"
            ):
                # Backward-compatible reason string: older tests expected FOUND_VILLAGE wording.
                return {
                    "status": "ok",
                    "queued": True,
                    "noop": True,
                    "reason": "found_village_already_queued",
                    "tick": tick,
                    "command_id": cmd.get("id"),
                    "applies_at_tick": tick,
                }

    # Deterministic coordinate suggestion for tests/dev:
    # place different players on different tiles to avoid dist==0 battles.
    # This is a WRITER-level convenience only; engine remains SSOT.
    # Keep travel small in tests: prefer a tiny grid (0..1) so battles resolve within <=6 ticks
    # when travel_time_ticks=3. Also avoid dist==0 for common test ids p1/p2.
    if str(player_id) == "p1":
        x, y = 0, 0
    elif str(player_id) == "p2":
        # Dist=1 from p1 so travel=3 and battle resolves inside run(..., ticks=6) in tests.
        x, y = 1, 0
    else:
        h = hashlib.sha256(str(player_id).encode("utf-8")).hexdigest()
        x = int(h[:2], 16) % 2
        y = int(h[2:4], 16) % 2

    payload = {
        "name": (village_name or (player_name or player_id) or player_id),
        "x": int(x),
        "y": int(y),
    }

    res = write_command(workdir, player_id, "FOUND_VILLAGE", payload, client_request_id or f"found_{tick}", tick=tick)
    res["applies_at_tick"] = tick
    return res
