import json
import os
import tempfile
import zipfile
from typing import Optional, Tuple, List

from aurion.tools.proof import verify_proof


def _find_first(existing_paths: List[str], *candidates: str) -> Optional[str]:
    s = set(p.replace("\\", "/") for p in existing_paths)
    for c in candidates:
        c = c.replace("\\", "/")
        if c in s:
            return c
    return None


def verify_bundle_zip(zip_path: str) -> Tuple[bool, str]:
    """Verify an exported bundle zip by extracting it and verifying the embedded runtime proof.

    Contract/proof are expected inside the zip under:
      - workdir/contract.json
      - workdir/proof.json

    Returns: (ok, message)
    """
    if not os.path.exists(zip_path):
        return False, f"zip_not_found: {zip_path}"

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        contract_arc = _find_first(names, "workdir/contract.json", "contract.json")
        proof_arc = _find_first(names, "workdir/proof.json", "proof.json")

        if not contract_arc:
            return False, "missing_contract_in_zip"
        if not proof_arc:
            return False, "missing_proof_in_zip"

        with tempfile.TemporaryDirectory() as td:
            # Extract everything so verify_proof can hash referenced files deterministically.
            zf.extractall(td)

            # Exported bundles store working files under workdir/.
            # Proof key_files are relative to the Studio workdir root, so verify against td/workdir when present.
            workdir_root = td
            workdir_dir = os.path.join(td, 'workdir')
            if os.path.isdir(workdir_dir):
                workdir_root = workdir_dir

            contract_path = os.path.join(td, contract_arc)
            proof_path = os.path.join(td, proof_arc)

            try:
                # PART A1: verify_proof returns (bool, Optional[str]) tuple
                proof_ok, proof_reason = verify_proof(proof_path, contract_path, workdir_root)
                if proof_ok:
                    return (True, "ok")
                else:
                    # PART A3: Return reason without "VERDICT:" prefix (CLI adds it)
                    reason = proof_reason if proof_reason else "verify_proof_failed"
                    return (False, reason)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
                # PART A3: Return exception detail without "VERDICT:" prefix
                return False, f"verify_exception: {type(e).__name__}: {e}"
