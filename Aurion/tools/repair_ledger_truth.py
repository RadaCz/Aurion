import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps


def _sha256_bytes(b: bytes) -> str:
    h = hashlib.sha256()
    h.update(b)
    return h.hexdigest()


def _normalize_amount(obj: Any) -> Dict[str, int] | None:
    if not isinstance(obj, dict):
        return None
    out: Dict[str, int] = {}
    for k, v in obj.items():
        try:
            out[str(k)] = int(v or 0)
        except (ValueError, TypeError):
            return None
    return out


def repair_ledger(workdir: str) -> Dict[str, Any]:
    wd = Path(workdir)
    ledger = wd / "ledger.jsonl"
    reports = wd / "reports"
    backup = wd / "backup"
    reports.mkdir(parents=True, exist_ok=True)
    backup.mkdir(parents=True, exist_ok=True)

    raw = ledger.read_bytes() if ledger.exists() else b""
    orig_sha = _sha256_bytes(raw)
    lines = raw.decode("utf-8", errors="replace").splitlines()

    kept: List[Dict[str, Any]] = []
    dropped: List[Tuple[int, str]] = []
    for idx, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except (json.JSONDecodeError, ValueError, TypeError):
            dropped.append((idx, "json_parse_error"))
            continue
        if not isinstance(obj, dict):
            dropped.append((idx, "non_object"))
            continue
        amt = _normalize_amount(obj.get("amount"))
        if amt is None:
            dropped.append((idx, "invalid_amount"))
            continue
        obj2 = dict(obj)
        obj2["amount"] = amt
        kept.append(obj2)

    out_lines = [canonical_dumps(o) for o in kept]
    repaired_bytes = ("\n".join(out_lines) + ("\n" if out_lines else "")).encode("utf-8")
    repaired_sha = _sha256_bytes(repaired_bytes)

    if ledger.exists():
        bname = f"ledger.jsonl.backup_sha256_{orig_sha}.txt"
        (backup / bname).write_bytes(raw)

    tmp = ledger.with_suffix(".jsonl.tmp")
    tmp.write_bytes(repaired_bytes)
    os.replace(tmp, ledger)

    rep = {
        "schema": "ledger_repair_v0",
        "workdir": str(wd),
        "original_sha256": orig_sha,
        "repaired_sha256": repaired_sha,
        "kept_entries": len(kept),
        "dropped_entries": len(dropped),
        "dropped_reasons": [r for _, r in dropped[:200]],
    }
    rep_path = reports / "ledger_repair.json"
    rep_path.write_text(canonical_dumps(rep) + "\n", encoding="utf-8", newline="\n")
    return {"ok": True, "report": str(rep_path)}


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("Usage: python -m tools.repair_ledger_truth <workdir>")
        raise SystemExit(2)
    res = repair_ledger(sys.argv[1])
    print(json.dumps(res, ensure_ascii=False, sort_keys=True))
