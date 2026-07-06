"""Agent delivery bundle V1 (AGENT_SERVICE_MVP).

Builds the customer delivery ZIP for an agent order and verifies it
independently. Follows the deterministic ZIP pattern of
studio/receipt_bundle_v1.py (fixed timestamps, sorted entries, 0o644).

Bundle contents (all required — a missing piece fails closed):
  agent_contract.json, scope.md, setup_guide.md, runbook.md,
  known_limitations.md, monitoring_template.md, sample_input.json,
  expected_output.json, test_cases.json, run_evidence.json, ai_mode.json,
  manifest.json (SHA-256 of every other file, deterministic order)

Preconditions enforced server-side AND here (defense in depth):
  - latest run verdict is AGENT_RUN_PASS, or AGENT_RUN_ESCALATED with a
    recorded human approval
  - human approval recorded (approval store is the truth)

Security:
  - archive names are validated against traversal / absolute paths (Zip Slip)
  - verification recomputes SHA-256 of every entry and fails closed on any
    mismatch, extra file, missing file, or unsafe name
"""

from __future__ import annotations

import hashlib
import json
import os
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps
from studio.agents.client_intake_agent_v1 import AI_MODE, agent_dir
from studio.agents.order_phases_v1 import get_approval, mark_phase
from studio.monitoring.agent_run_log_v1 import latest_run_record

BUNDLE_SCHEMA_ID = "agent_delivery_bundle_manifest_v1"
_FIXED_ZIP_DT = (2020, 1, 1, 0, 0, 0)

TEMPLATE_DOC_FILES = (
    "scope.md",
    "setup_guide.md",
    "runbook.md",
    "known_limitations.md",
    "monitoring_template.md",
    "sample_input.json",
    "expected_output.json",
    "test_cases.json",
)

CUSTOMER_OUTPUT_FILES = (
    "scope.md",
    "project_checklist.md",
    "client_reply_draft.md",
    "missing_information.json",
    "escalation_decision.json",
    "approval_state.json",
)

RC_APPROVAL_REQUIRED = "approval_required"
RC_RUN_REQUIRED = "run_required"
RC_VERDICT_NOT_DELIVERABLE = "verdict_not_deliverable"
RC_TEMPLATE_INCOMPLETE = "template_incomplete"
RC_AGENT_ARTIFACTS_MISSING = "agent_artifacts_missing"
RC_WRITE_FAILED = "write_failed"

VC_OK = ""
VC_UNSAFE_PATH = "unsafe_archive_path"
VC_MANIFEST_MISSING = "manifest_missing"
VC_MANIFEST_INVALID = "manifest_invalid"
VC_HASH_MISMATCH = "hash_mismatch"
VC_FILE_SET_MISMATCH = "file_set_mismatch"
VC_ZIP_INVALID = "zip_invalid"


def _template_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "templates" / "client_intake_agent_v1"


def bundle_out_rel(order_id: str) -> str:
    return f"exports/agent_bundle_{order_id}.zip"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_safe_archive_name(name: str) -> bool:
    """Reject Zip Slip / traversal / absolute / drive-letter archive names."""
    if not isinstance(name, str) or not name:
        return False
    n = name.replace("\\", "/")
    if n.startswith("/") or ":" in n:
        return False
    parts = n.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return False
    return True


def collect_bundle_files(workdir: str, order_id: str) -> Tuple[List[Tuple[str, bytes]], List[str]]:
    """Collect (arcname, bytes) for the bundle. Returns (files, reason_codes)."""
    codes: List[str] = []
    files: List[Tuple[str, bytes]] = []

    tdir = _template_dir()
    for fn in TEMPLATE_DOC_FILES:
        p = tdir / fn
        if not p.is_file():
            codes.append(f"{RC_TEMPLATE_INCOMPLETE}:{fn}")
            continue
        files.append((fn, p.read_bytes()))

    adir = Path(agent_dir(workdir, order_id))
    contract_p = adir / "agent_contract.json"
    if not contract_p.is_file():
        codes.append(f"{RC_AGENT_ARTIFACTS_MISSING}:agent_contract.json")
    else:
        # Order-specific contract replaces nothing; it IS the canonical
        # agent_contract.json of the delivery (template docs describe it).
        files = [(a, b) for (a, b) in files if a != "agent_contract.json"]
        files.append(("agent_contract.json", contract_p.read_bytes()))

    outputs_dir = adir / "outputs"
    for fn in CUSTOMER_OUTPUT_FILES:
        p = outputs_dir / fn
        if not p.is_file():
            codes.append(f"{RC_AGENT_ARTIFACTS_MISSING}:outputs/{fn}")
            continue
        files.append((f"customer_outputs/{fn}", p.read_bytes()))

    run = latest_run_record(workdir, order_id)
    if run is None:
        codes.append(RC_RUN_REQUIRED)
    else:
        approval = get_approval(workdir, order_id)
        # NOTE: no workflow phase here — evidence must be byte-stable across
        # repeated downloads (phase advances to DELIVERY_READY after build).
        evidence = {
            "schema": "agent_run_evidence_v1",
            "run": run,
            "approval": approval,
        }
        files.append(("run_evidence.json", (canonical_dumps(evidence) + "\n").encode("utf-8")))

    ai_mode_p = adir / "ai_mode.json"
    if ai_mode_p.is_file():
        files.append(("ai_mode.json", ai_mode_p.read_bytes()))
    else:
        files.append(("ai_mode.json", (canonical_dumps(AI_MODE) + "\n").encode("utf-8")))

    return files, codes


def check_delivery_allowed(workdir: str, order_id: str) -> Dict[str, Any]:
    """Server-truth delivery gate. Returns {ok, code}.

    A1.1 authority rule: the stored human approval must be BOUND to exactly
    the artifacts being delivered — same latest run_id, same contract bytes,
    same outputs bytes. Any new run, intake change, contract change or output
    change breaks the binding and delivery is rejected with
    `approval_required` (customer-safe; internally the mismatch means the
    approval is stale).
    """
    from studio.agents.artifact_binding_v1 import binding_matches, compute_artifact_binding

    run = latest_run_record(workdir, order_id)
    if run is None:
        return {"ok": False, "code": RC_RUN_REQUIRED}
    verdict = str(run.get("verdict") or "")
    approval = get_approval(workdir, order_id)
    if not bool(approval.get("approved")):
        return {"ok": False, "code": RC_APPROVAL_REQUIRED}
    if verdict not in ("AGENT_RUN_PASS", "AGENT_RUN_ESCALATED"):
        # AGENT_RUN_ESCALATED is deliverable only WITH the human approval
        # verified above; FAILED/BLOCKED_INPUT never are.
        return {"ok": False, "code": RC_VERDICT_NOT_DELIVERABLE}
    current = compute_artifact_binding(workdir, order_id)
    if current.get("run_id") != str(run.get("run_id") or ""):
        return {"ok": False, "code": RC_APPROVAL_REQUIRED}
    if not binding_matches(approval, current):
        return {"ok": False, "code": RC_APPROVAL_REQUIRED}
    return {"ok": True, "code": ""}


def build_agent_delivery_bundle(workdir: str, order_id: str) -> Dict[str, Any]:
    """Build the deterministic delivery ZIP. Fails closed on any gap.

    Returns {ok, code, zip_rel, zip_path, bundle_sha256, manifest_sha256}.
    """
    oid = str(order_id or "")
    gate = check_delivery_allowed(workdir, oid)
    if not gate["ok"]:
        return {"ok": False, "code": gate["code"], "zip_rel": "", "zip_path": "",
                "bundle_sha256": "", "manifest_sha256": ""}

    files, codes = collect_bundle_files(workdir, oid)
    if codes:
        return {"ok": False, "code": codes[0], "zip_rel": "", "zip_path": "",
                "bundle_sha256": "", "manifest_sha256": ""}

    for arc, _ in files:
        if not is_safe_archive_name(arc):
            return {"ok": False, "code": VC_UNSAFE_PATH, "zip_rel": "", "zip_path": "",
                    "bundle_sha256": "", "manifest_sha256": ""}

    files_sorted = sorted(files, key=lambda it: it[0])
    manifest = {
        "schema": BUNDLE_SCHEMA_ID,
        "order_id": oid,
        "agent_id": "client_intake_agent_v1",
        "files": [{"path": arc, "sha256": _sha256_bytes(data)} for arc, data in files_sorted],
    }
    mbytes = (canonical_dumps(manifest) + "\n").encode("utf-8")

    out_rel = bundle_out_rel(oid)
    out_path = Path(workdir) / out_rel
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = out_path.with_suffix(out_path.suffix + ".tmp")
        if tmp.exists():
            tmp.unlink()
        with zipfile.ZipFile(str(tmp), mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            entries = files_sorted + [("manifest.json", mbytes)]
            for arc, data in sorted(entries, key=lambda it: it[0]):
                info = zipfile.ZipInfo(filename=arc, date_time=_FIXED_ZIP_DT)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (0o644 & 0xFFFF) << 16
                z.writestr(info, data)
        if out_path.exists():
            out_path.unlink()
        tmp.replace(out_path)
    except OSError:
        return {"ok": False, "code": RC_WRITE_FAILED, "zip_rel": "", "zip_path": "",
                "bundle_sha256": "", "manifest_sha256": ""}

    bundle_sha = _sha256_bytes(out_path.read_bytes())
    # A1.1: phase transitions are authoritative — a rejected transition means
    # the bundle must not be treated as finalized.
    ph = mark_phase(workdir, oid, "DELIVERY_READY")
    if not ph.get("ok"):
        try:
            out_path.unlink()
        except OSError:
            pass
        return {"ok": False, "code": str(ph.get("code") or "invalid_transition"), "zip_rel": "",
                "zip_path": "", "bundle_sha256": "", "manifest_sha256": ""}
    return {
        "ok": True,
        "code": "",
        "zip_rel": out_rel,
        "zip_path": str(out_path),
        "bundle_sha256": bundle_sha,
        "manifest_sha256": _sha256_bytes(mbytes),
    }


def verify_agent_delivery_bundle(zip_path: str) -> Dict[str, Any]:
    """Independently verify a delivery bundle. Fails closed.

    Checks: readable zip, safe archive names, manifest present + valid,
    exact file-set match, SHA-256 of every file matches the manifest.
    """
    try:
        with zipfile.ZipFile(zip_path, "r") as z:
            names = z.namelist()
            for n in names:
                if not is_safe_archive_name(n):
                    return {"ok": False, "code": VC_UNSAFE_PATH, "detail": n}
            if "manifest.json" not in names:
                return {"ok": False, "code": VC_MANIFEST_MISSING, "detail": ""}
            try:
                manifest = json.loads(z.read("manifest.json").decode("utf-8"))
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
                return {"ok": False, "code": VC_MANIFEST_INVALID, "detail": ""}
            if not isinstance(manifest, dict) or manifest.get("schema") != BUNDLE_SCHEMA_ID:
                return {"ok": False, "code": VC_MANIFEST_INVALID, "detail": ""}
            listed = manifest.get("files")
            if not isinstance(listed, list) or not listed:
                return {"ok": False, "code": VC_MANIFEST_INVALID, "detail": ""}

            listed_paths: List[str] = []
            for item in listed:
                if not isinstance(item, dict):
                    return {"ok": False, "code": VC_MANIFEST_INVALID, "detail": ""}
                p = item.get("path")
                h = item.get("sha256")
                if not isinstance(p, str) or not isinstance(h, str):
                    return {"ok": False, "code": VC_MANIFEST_INVALID, "detail": ""}
                if not is_safe_archive_name(p):
                    return {"ok": False, "code": VC_UNSAFE_PATH, "detail": p}
                listed_paths.append(p)

            actual = sorted(n for n in names if n != "manifest.json")
            if sorted(listed_paths) != actual:
                return {"ok": False, "code": VC_FILE_SET_MISMATCH, "detail": ""}

            for item in listed:
                data = z.read(item["path"])
                if _sha256_bytes(data) != item["sha256"]:
                    return {"ok": False, "code": VC_HASH_MISMATCH, "detail": item["path"]}
    except (OSError, zipfile.BadZipFile, KeyError):
        return {"ok": False, "code": VC_ZIP_INVALID, "detail": ""}
    return {"ok": True, "code": VC_OK, "detail": ""}
