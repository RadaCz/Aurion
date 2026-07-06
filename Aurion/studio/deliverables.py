import json, os
from typing import Dict, Any, List, Optional

def _manifest_path(workdir: str) -> str:
    return os.path.join(workdir, "exports", "manifest.json")

def _load(workdir: str) -> Dict[str, Any]:
    p = _manifest_path(workdir)
    if not os.path.exists(p):
        return {"version": 1, "items": []}
    # Accept UTF-8 with optional BOM (common on Windows PowerShell).
    with open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)

def _atomic_write(path: str, obj: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
    os.replace(tmp, path)

def record_deliverable(
    workdir: str,
    *,
    order_id: str,
    stage: str,
    run_id: str,
    sha256: str,
    zip_relpath: str,
    key_files: List[str],
    kind: str = "bundle",
    contract: Optional[str] = None,
) -> Dict[str, Any]:
    mf = _load(workdir)
    items = list(mf.get("items", []))
    # idempotent: if an identical deliverable was already recorded, return it (no duplicates)
    normalized_zip = zip_relpath.replace("\\", "/")
    for it in items:
        if (
            it.get("kind") == kind
            and it.get("order_id") == order_id
            and it.get("stage") == stage
            and it.get("run_id") == run_id
            and it.get("sha256") == sha256
            and it.get("zip") == normalized_zip
        ):
            return it

    seq = len(items) + 1
    rec: Dict[str, Any] = {
        "id": sha256[:16],
        "seq": seq,
        "kind": kind,
        "order_id": order_id,
        "stage": stage,
        "run_id": run_id,
        "sha256": sha256,
        "zip": normalized_zip,
        "key_files": list(key_files),
    }
    if contract:
        rec["contract"] = contract
    items.append(rec)
    mf["items"] = items
    _atomic_write(_manifest_path(workdir), mf)
    return rec

def list_deliverables(workdir: str) -> List[Dict[str, Any]]:
    mf = _load(workdir)
    items = mf.get("items", [])
    return sorted(items, key=lambda x: (x.get("seq", 0), x.get("id","")))

def find_deliverable(workdir: str, deliverable_id: str) -> Optional[Dict[str, Any]]:
    for it in list_deliverables(workdir):
        if it.get("id") == deliverable_id:
            return it
    return None
