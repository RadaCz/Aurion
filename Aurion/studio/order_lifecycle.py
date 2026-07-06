from __future__ import annotations

import json
import hashlib
import os
from typing import Dict

from aurion_core.canonical_json import canonical_dumps
from aurion_core.truth import append_event
from pathlib import Path


# v223: Studio order lifecycle (runtime-only)
# Path: <work_root>/.aurion/status/orders_status.json
# Stages are monotonic: never move backward.

_STAGE_ORDER = (
    "CREATED",
    "PAID",
    "BUILT",
    "VERIFIED",
    "DOWNLOADED",
)


def orders_status_path(*, workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "status", "orders_status.json")


def _read_json(path: str) -> Dict[str, object]:
    # Accept UTF-8 with optional BOM.
    with open(path, "r", encoding="utf-8-sig") as f:
        obj = json.load(f)
    if isinstance(obj, dict):
        return obj
    return {}


def read_orders_status(*, workdir: str) -> Dict[str, Dict[str, object]]:
    p = orders_status_path(workdir=workdir)
    if not os.path.exists(p):
        return {}
    try:
        raw = _read_json(p)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return {}
    out: Dict[str, Dict[str, object]] = {}
    for k, v in raw.items():
        if not isinstance(k, str) or not k:
            continue
        if isinstance(v, dict):
            out[k] = dict(v)
        else:
            out[k] = {"stage": str(v)}
    return out


def _atomic_write(path: str, obj: Dict[str, object]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(canonical_dumps(obj))
    os.replace(tmp, path)


def stage_rank(stage: str) -> int:
    s = str(stage or "")
    try:
        return _STAGE_ORDER.index(s)
    except ValueError:
        return -1


def get_stage(*, workdir: str, order_id: str) -> str:
    st = read_orders_status(workdir=workdir)
    rec = st.get(str(order_id), {})
    if isinstance(rec, dict):
        v = rec.get("stage")
        if isinstance(v, str) and v:
            return v
    return ""


def mark_stage(*, workdir: str, order_id: str, stage: str) -> Dict[str, object]:
    """Monotonic stage update.

    Returns the updated record for this order_id.
    """
    oid = str(order_id)
    want = str(stage)
    if not oid:
        return {"stage": ""}

    cur_all = read_orders_status(workdir=workdir)
    cur_rec = cur_all.get(oid, {})
    cur_stage = ""
    if isinstance(cur_rec, dict):
        v = cur_rec.get("stage")
        if isinstance(v, str):
            cur_stage = v

    cur_rank = stage_rank(cur_stage)
    want_rank = stage_rank(want)
    # Unknown stage is rejected (no write).
    if want_rank < 0:
        return {"stage": cur_stage}

    # Monotonic: if we already are at a later stage, keep it.
    if cur_rank >= want_rank:
        new_stage = cur_stage
    else:
        new_stage = want

    # If stage does not change, keep status stable and do not emit events.
    if new_stage == cur_stage:
        return {"stage": new_stage}

    rec: Dict[str, object] = {"stage": new_stage}
    cur_all[oid] = rec
    _atomic_write(orders_status_path(workdir=workdir), cur_all)

    _emit_studio_lifecycle_ops_event(workdir=workdir, order_id=oid, stage=new_stage)
    return rec


def _read_last_event_seq(*, events_path: str) -> int:
    """Return the max seq present in ops events log.

    Paranoid hardening:
    - deterministic w.r.t. file contents
    - advances from max(seq) among parsable dict events
    - ignores garbage / unparsable lines
    - fallback = stable count of non-empty lines
    """

    if not os.path.isfile(events_path):
        return 0

    max_seq = -1
    non_empty = 0

    try:
        with open(events_path, "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                non_empty += 1
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(obj, dict) and isinstance(obj.get("seq"), int):
                    s = int(obj["seq"])
                    if s > max_seq:
                        max_seq = s
    except OSError:
        return 0

    if max_seq >= 0:
        return max_seq

    return non_empty


def _studio_stage_to_event_type(stage: str) -> str:
    st = (stage or "").strip().upper()
    mapping: Dict[str, str] = {
        "CREATED": "ORDER_CREATED",
        "PAID": "PAYMENT_CONFIRMED",
        "VERIFIED": "DELIVERY_READY",
        "DOWNLOADED": "DELIVERY_SHIPPED",
    }
    return mapping.get(st, "STUDIO_STAGE_CHANGED")


def _emit_studio_lifecycle_ops_event(*, workdir: str, order_id: str, stage: str) -> None:
    # Fail-closed: lifecycle tracking must never break the main flow.
    try:
        events_path = os.path.join(workdir, "events.jsonl")
        seq = _read_last_event_seq(events_path=events_path) + 1
        ev = {
            "schema": "ops_event_v1",
            "seq": seq,
            "type": _studio_stage_to_event_type(stage),
            "order_id": str(order_id),
            "stage": str(stage),
        }
        append_event(Path(workdir), event=ev)
    except (OSError, ValueError, TypeError):
        return


def reproduce_latest_deliverable(*, workdir: str, order_id: str, seed: int) -> Dict[str, object]:
    """Deterministically materialize studio/out/demo/{manifest.json,receipt.json} from exports/manifest.json.

    This is a minimal "true factory" primitive: reproduce output from the canonical exports manifest.
    No time/random/uuid.
    """
    oid = str(order_id)
    seed_i = int(seed)

    exports_manifest_path = os.path.join(workdir, "exports", "manifest.json")

    def _sha256_file(path: str) -> str:
        try:
            b = open(path, "rb").read()
        except OSError:
            return ""
        return hashlib.sha256(b).hexdigest()

    # If exports/manifest.json is missing (common before the first export), synthesize a minimal
    # deterministic manifest from canonical workdir sources. This keeps the trust gate usable
    # for first-time flows and for clean work_root bootstrap.
    if os.path.isfile(exports_manifest_path):
        try:
            raw = open(exports_manifest_path, "rb").read()
        except OSError:
            return {"ok": False, "code": "read_failed", "reason": "failed to read exports/manifest.json", "stage": "DEMO_READY"}
    else:
        sources = [
            os.path.join(workdir, "orders", f"{oid}.json"),
            os.path.join(workdir, "payments", f"{oid}.json"),
            os.path.join(workdir, "outputs", oid, "demo.json"),
            os.path.join(workdir, "outputs", oid, "full.json"),
        ]
        items = []
        for p in sorted(sources):
            if os.path.isfile(p):
                items.append({"path": os.path.relpath(p, workdir).replace("\\", "/"), "sha256": _sha256_file(p)})

        manifest_obj = {
            "schema": "studio_deliverable_manifest_v1",
            "schema_version": 1,
            "order_id": oid,
            "seed": seed_i,
            "items": items,
            "note": "synthetic_manifest_before_first_export",
        }
        raw = (canonical_dumps(manifest_obj) + "\n").encode("utf-8")

    sha = hashlib.sha256(raw).hexdigest()

    out_dir = os.path.join(workdir, "studio", "out", "demo")
    os.makedirs(out_dir, exist_ok=True)
    manifest_out = os.path.join(out_dir, "manifest.json")
    receipt_out = os.path.join(out_dir, "receipt.json")

    # Seed is made real by being embedded into receipt + also affecting a deterministic workdir label.
    work_label = f"belief_workdir_v1_seed_{seed_i}"

    try:
        with open(manifest_out, "wb") as f:
            f.write(raw)
    except OSError:
        return {"ok": False, "code": "write_failed", "reason": "failed to write manifest.json", "stage": "DEMO_READY"}

    receipt_obj = {
        "schema": "studio_receipt_v1",
        "order_id": oid,
        "stage": "DEMO_READY",
        "seed": seed_i,
        "work_label": work_label,
        "manifest_sha256": sha,
    }
    try:
        with open(receipt_out, "w", encoding="utf-8", newline="\n") as f:
            f.write(canonical_dumps(receipt_obj))
    except OSError:
        return {"ok": False, "code": "write_failed", "reason": "failed to write receipt.json", "stage": "DEMO_READY"}

    # Lifecycle: mark BUILT once the deliverable materialization exists.
    mark_stage(workdir=workdir, order_id=oid, stage="BUILT")

    return {
        "ok": True,
        "code": "",
        "reason": "",
        "stage": "DEMO_READY",
        "manifest_sha256": sha,
        "receipt_manifest_sha256": sha,
    }
