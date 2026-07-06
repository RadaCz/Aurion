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


def _read_lines(p: Path) -> List[str]:
    if not p.exists():
        return []
    return p.read_text(encoding="utf-8").splitlines()


def _is_valid_obj(obj: Any) -> bool:
    return isinstance(obj, dict) and "type" in obj


def repair_market_journal(workdir: str) -> Dict[str, Any]:
    wd = Path(workdir)
    journal = wd / "trade_events.jsonl"
    disabled = wd / "market_disabled.json"
    reports = wd / "reports"
    backup = wd / "backup"
    reports.mkdir(parents=True, exist_ok=True)
    backup.mkdir(parents=True, exist_ok=True)

    raw_lines = _read_lines(journal)
    kept: List[Dict[str, Any]] = []
    dropped: List[Tuple[int, str]] = []

    for idx, line in enumerate(raw_lines):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except (json.JSONDecodeError, ValueError, TypeError):
            dropped.append((idx, "json_parse_error"))
            continue
        if not _is_valid_obj(obj):
            dropped.append((idx, "invalid_object"))
            continue
        kept.append(obj)

    original_bytes = journal.read_bytes() if journal.exists() else b""
    original_sha = _sha256_bytes(original_bytes)

    repaired = wd / "trade_events_repaired.jsonl"
    out_lines = [canonical_dumps(o) for o in kept]
    repaired_bytes = ("\n".join(out_lines) + ("\n" if out_lines else "")).encode("utf-8")
    repaired.write_bytes(repaired_bytes)
    repaired_sha = _sha256_bytes(repaired_bytes)

    if journal.exists():
        bname = f"trade_events.jsonl.backup_sha256_{original_sha}.txt"
        (backup / bname).write_bytes(original_bytes)

    tmp = journal.with_suffix(".jsonl.tmp")
    tmp.write_bytes(repaired_bytes)
    os.replace(tmp, journal)

    if disabled.exists():
        try:
            disabled.unlink()
        except OSError:
            pass

    rep = {
        "schema": "market_journal_repair_v0",
        "workdir": str(wd),
        "original_sha256": original_sha,
        "repaired_sha256": repaired_sha,
        "kept_events": len(kept),
        "dropped_events": len(dropped),
        "dropped_reasons": [r for _, r in dropped[:200]],
    }
    rep_path = reports / "market_journal_repair.json"
    rep_path.write_text(canonical_dumps(rep) + "\n", encoding="utf-8", newline="\n")
    return {"ok": True, "report": str(rep_path)}


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("Usage: python -m tools.repair_market_journal <workdir>")
        raise SystemExit(2)
    res = repair_market_journal(sys.argv[1])
    print(json.dumps(res, ensure_ascii=False, sort_keys=True))
