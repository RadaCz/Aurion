from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps


def _ledger_path(workdir: str) -> Path:
    return Path(workdir) / "wallet_ledger.jsonl"

def _wallet_cfg(workdir: str) -> Dict[str, Any]:
    from game.mvp.world_config import load_world_config
    cfg = load_world_config(workdir)
    wc = cfg.get("wallet") if isinstance(cfg, dict) else {}
    return wc if isinstance(wc, dict) else {}


def _wallet_sink_accounts(workdir: str) -> set[str]:
    wc = _wallet_cfg(workdir)
    raw = wc.get("sink_accounts") if isinstance(wc, dict) else []
    out = {str(a) for a in raw if isinstance(a, str) and a}
    # Deterministic sink-set baseline: always include the canonical sinks.
    # This keeps fee-sink wiring fail-closed without forcing every test/profile
    # to explicitly repeat the default sink_accounts list.
    return out.union({"sink", "treasury"})


def _wallet_allow_negative(workdir: str) -> bool:
    wc = _wallet_cfg(workdir)
    return bool(wc.get("allow_negative") is True)



def append_wallet_event(workdir: str, *, event: Dict[str, Any]) -> None:
    """Append a deterministic wallet ledger entry (write-only)."""
    p = _ledger_path(workdir)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(event) + "\n")


def append_wallet_event_deduped(workdir: str, *, event: Dict[str, Any]) -> bool:
    """Append event if tx_id not already present.

    Invariants
      - tx_id is mandatory
      - sink accounts cannot be debited
      - negative balances are forbidden unless world_config.wallet.allow_negative is True
      - dedupe is exact-match on tx_id (tail scan)

    Returns False only when a duplicate tx_id is detected.
    """
    tx_id = str(event.get("tx_id") or "").strip()
    if not tx_id:
        return False

    amt = event.get("amount") if isinstance(event.get("amount"), dict) else {}
    if not isinstance(amt, dict):
        amt = {}
    frm = str(event.get("from") or "").strip()
    to = str(event.get("to") or "").strip()

    # Enforce sink invariants and non-negative balances (fail-closed).
    sink_set = _wallet_sink_accounts(workdir)
    if frm and frm in sink_set and any(int(v or 0) > 0 for v in amt.values()):
        raise AssertionError("WALLET_SINK_DEBIT_FORBIDDEN")

    if frm and frm != "mint" and (not _wallet_allow_negative(workdir)):
        # Compute current balances and reject overdraft.
        bals = compute_wallet_balances(workdir)
        curmap = bals.get(frm) if isinstance(bals.get(frm), dict) else {}
        for k, v in sorted(amt.items()):
            try:
                iv = int(v or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                iv = 0
            if iv <= 0:
                continue
            have = 0
            try:
                have = int((curmap or {}).get(k) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                have = 0
            if int(have) - int(iv) < 0:
                raise AssertionError("WALLET_NEGATIVE_NOT_ALLOWED")

    p = _ledger_path(workdir)
    if p.exists():
        try:
            for line in p.read_text(encoding="utf-8").splitlines()[-20000:]:
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                    raise AssertionError("WALLET_LEDGER_PARSE_FAILED") from e
                if str(obj.get("tx_id") or "") == tx_id:
                    return False
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("WALLET_LEDGER_CHECK_FAILED") from e
    append_wallet_event(workdir, event=event)
    return True


def compute_wallet_balances(workdir: str) -> Dict[str, Dict[str, int]]:
    """Project balances from ledger (write-only)."""
    out: Dict[str, Dict[str, int]] = {}
    p = _ledger_path(workdir)
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("WALLET_LEDGER_PARSE_FAILED") from e
        if not isinstance(ev, dict):
            continue
        amt = ev.get("amount") if isinstance(ev.get("amount"), dict) else {}
        if not isinstance(amt, dict):
            continue
        frm = str(ev.get("from") or "").strip()
        to = str(ev.get("to") or "").strip()
        for k, v in amt.items():
            try:
                iv = int(v or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                iv = 0
            if frm:
                bal = out.setdefault(frm, {})
                bal[k] = int(bal.get(k, 0) or 0) - int(iv)
            if to:
                bal = out.setdefault(to, {})
                bal[k] = int(bal.get(k, 0) or 0) + int(iv)
    return out


def wallet_ledger_proof(workdir: str) -> Dict[str, Any]:
    """Return a simple hash/count proof for the internal wallet ledger."""
    p = _ledger_path(workdir)
    if not p.exists():
        return {"ok": True, "count": 0, "sha256": None}
    data = p.read_bytes()
    count = len([ln for ln in data.splitlines() if ln.strip()])
    return {"ok": True, "count": int(count), "sha256": hashlib.sha256(data).hexdigest()}


def export_wallet_ledger(workdir: str, *, out_path: Optional[Path] = None) -> Dict[str, Any]:
    """Export the ledger to a deterministic file path (no chain)."""
    p = _ledger_path(workdir)
    if not p.exists():
        return {"ok": False, "error": "ledger_missing"}
    out = out_path or (Path(workdir) / "exports" / "wallet_ledger_export.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(p.read_bytes())
    proof = wallet_ledger_proof(workdir)
    return {"ok": True, "export_path": str(out), "proof": proof}
