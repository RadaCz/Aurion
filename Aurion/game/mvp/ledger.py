from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from aurion_core.canonical_json import canonical_dumps


class LedgerCorruptionError(ValueError):
    """Raised when ledger.jsonl cannot be parsed or contains invalid numeric fields."""


def _ledger_path(workdir: str) -> Path:
    return Path(workdir) / "ledger.jsonl"


def _wallet_mirror_path(workdir: str) -> Path:
    return Path(workdir) / "wallet_ledger.jsonl"


def _index_path(workdir: str) -> Path:
    ops = Path(workdir) / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    return ops / "ledger_index.json"


def _load_index(workdir: str) -> Dict[str, Any]:
    p = _index_path(workdir)
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(obj, dict):
            return {"schema": "ledger_index_v1", "tx": {}}
        if not isinstance(obj.get("tx"), dict):
            obj["tx"] = {}
        obj.setdefault("schema", "ledger_index_v1")
        return obj
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {"schema": "ledger_index_v1", "tx": {}}


def _save_index(workdir: str, idx: Dict[str, Any]) -> None:
    p = _index_path(workdir)
    p.write_text(canonical_dumps(idx) + "\n", encoding="utf-8")


def _epoch_id(workdir: str) -> int:
    """Return current epoch_id for namespacing dedupe keys.

    This is a HARDENING measure: tx_id dedupe should be stable across long runs
    and should not allow ancient tx_ids to become valid again after pruning.
    Epoch id is truth-derived from world.json and is deterministic.
    """
    try:
        w = Path(workdir) / "world.json"
        if not w.exists():
            return 1
        obj = json.loads(w.read_text(encoding="utf-8"))
        if not isinstance(obj, dict):
            return 1
        eid = int(obj.get("epoch_id") or 1)
        return max(1, eid)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return 1


def append_entry(workdir: str, entry: Dict[str, Any]) -> Dict[str, Any]:
    """Append a ledger entry. Idempotent by tx_id."""
    tx_id = str(entry.get("tx_id") or "").strip()
    if not tx_id:
        return {"ok": False, "error": "missing_tx_id"}

    idx = _load_index(workdir)
    tx_map = idx.get("tx") if isinstance(idx.get("tx"), dict) else {}

    # Dedupe is epoch-namespaced: e<epoch_id>:<tx_id>
    # This prevents pruned history from reopening old tx_ids as valid.
    epoch = _epoch_id(workdir)
    dkey = f"e{epoch}:{tx_id}"
    if dkey in tx_map:
        return {"ok": True, "deduped": True}

    # Canonicalize minimal schema fields (FAIL-CLOSED: amounts must be int-convertible).
    raw_amount = entry.get("amount") if isinstance(entry.get("amount"), dict) else {}
    amount: Dict[str, int] = {}
    for k, v in raw_amount.items():
        try:
            amount[str(k)] = int(v or 0)
        except (ValueError, TypeError):
            return {"ok": False, "error": "invalid_amount"}
    rec = {
        "tx_id": tx_id,
        "tick": int(entry.get("tick") or 0),
        "reason": str(entry.get("reason") or ""),
        "amount": amount,
        "from": str(entry.get("from") or ""),
        "to": str(entry.get("to") or ""),
        "category": str(entry.get("category") or ""),
        "proof_hash": entry.get("proof_hash"),
    }

    p = _ledger_path(workdir)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(rec) + "\n")

    # Mirror to wallet_ledger.jsonl for wallet-only consumers.
    # Mirror failures should not corrupt truth ledger, but must not be swallowed silently.
    mirror_error: Exception | None = None
    try:
        wp = _wallet_mirror_path(workdir)
        with wp.open("a", encoding="utf-8") as f:
            f.write(canonical_dumps(rec) + "\n")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        mirror_error = e

    tx_map[dkey] = int(rec["tick"])
    if len(tx_map) > 200000:
        # prune deterministically by (tick, tx_id)
        items = sorted(tx_map.items(), key=lambda kv: (int(kv[1]), str(kv[0])))
        tx_map = dict(items[-200000:])
        idx["tx"] = tx_map
    _save_index(workdir, idx)
    if mirror_error is not None:
        return {"ok": True, "deduped": False, "mirror_error": str(mirror_error)}
    return {"ok": True, "deduped": False}


def iter_entries(workdir: str) -> Iterable[Dict[str, Any]]:
    p = _ledger_path(workdir)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except (json.JSONDecodeError, ValueError, TypeError):
            raise LedgerCorruptionError("ledger_corrupt_json")
        if isinstance(obj, dict):
            out.append(obj)
    return out


def project_balance(workdir: str, player_id: str) -> Dict[str, int]:
    pid = str(player_id or "")
    bal: Dict[str, int] = {}
    for ev in iter_entries(workdir):
        amt = ev.get("amount") if isinstance(ev.get("amount"), dict) else {}
        if str(ev.get("to") or "") == pid:
            for k, v in amt.items():
                try:
                    bal[k] = int(bal.get(k, 0) or 0) + int(v or 0)
                except (ValueError, TypeError):
                    raise LedgerCorruptionError("ledger_invalid_amount")
        if str(ev.get("from") or "") == pid:
            for k, v in amt.items():
                try:
                    bal[k] = int(bal.get(k, 0) or 0) - int(v or 0)
                except (ValueError, TypeError):
                    raise LedgerCorruptionError("ledger_invalid_amount")
    return {k: int(v) for k, v in bal.items()}
