
"""
Deterministic Runtime Proof (no timestamps).

proof.json contains:
- schema_version
- run_id (content-based)
- contract_sha256
- audit_sha256 (if audit exists)
- verdict
- tests_summary
- key_files_sha256 (optional map: relpath -> sha256)
"""
import os, json, hashlib
from aurion_core.canonical_json import canonical_dumps
from aurion_core.repo_guard import assert_path_not_in_repo
from pathlib import Path

SCHEMA_VERSION = "0.2"

def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def sha256_file(path: str) -> str:
    if not path:
        return ""
    p = Path(path)
    if not p.exists() or not p.is_file():
        return ""
    with p.open("rb") as f:
        return _sha256_bytes(f.read())

def _hash_key_files(workdir: str, relpaths):
    out = {}
    for rel in relpaths or []:
        p = os.path.join(workdir, rel)
        if os.path.exists(p) and os.path.isfile(p):
            out[rel.replace("\\","/")] = sha256_file(p)
        else:
            out[rel.replace("\\","/")] = None
    return out

def create_proof(run_dir: str, contract_path: str, workdir: str, verdict: str, tests_summary: dict, key_files=None):
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    contract_hash = sha256_file(contract_path)
    audit_path = os.path.join(workdir, "audit.json")
    audit_hash = sha256_file(audit_path) if os.path.exists(audit_path) else None

    key_hashes = _hash_key_files(workdir, key_files)

    seed = canonical_dumps({
        "contract": contract_hash,
        "audit": audit_hash,
        "verdict": verdict,
        "tests": tests_summary,
        "keys": key_hashes,
    }).encode("utf-8")
    run_id = _sha256_bytes(seed)[:16]

    proof = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "contract_sha256": contract_hash,
        "audit_sha256": audit_hash,
        "verdict": verdict,
        "tests_summary": tests_summary,
    }
    if key_files:
        proof["key_files_sha256"] = key_hashes

    proof_path = run_dir / "proof.json"
    assert_path_not_in_repo(proof_path)
    # Cross-OS determinism: enforce LF in proof artifacts.
    with open(proof_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(canonical_dumps(proof) + "\n")
    return str(proof_path)

def verify_proof(proof_path: str, contract_path: str, workdir: str):
    with open(proof_path, "r", encoding="utf-8") as f:
        proof = json.load(f)
    if proof.get("schema_version") != SCHEMA_VERSION:
        return False, "schema_version mismatch"

    expected_contract = sha256_file(contract_path)
    if proof.get("contract_sha256") != expected_contract:
        return False, "contract hash mismatch"

    audit_path = os.path.join(workdir, "audit.json")
    if proof.get("audit_sha256") is not None:
        if not os.path.exists(audit_path):
            return False, "audit missing"
        expected_audit = sha256_file(audit_path)
        if proof.get("audit_sha256") != expected_audit:
            return False, "audit hash mismatch"

    if "key_files_sha256" in proof:
        # Deterministic iteration: sorted keys (PART 3B hardening)
        for rel in sorted(proof["key_files_sha256"].keys()):
            h = proof["key_files_sha256"][rel]
            p = os.path.join(workdir, rel)
            if h is None:
                if os.path.exists(p):
                    return False, f"key file unexpectedly exists: {rel}"
            else:
                if not os.path.exists(p):
                    return False, f"key file missing: {rel}"
                if sha256_file(p) != h:
                    return False, f"key file hash mismatch: {rel}"

    return True, None
