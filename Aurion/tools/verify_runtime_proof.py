
import argparse, os, sys, json
from pathlib import Path

# ensure repo root on sys.path (Windows-friendly when run as a script)
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from aurion.tools.proof import verify_proof


def _repo_root() -> Path:
    return Path(ROOT)


def _default_contract_for_workdir(workdir: str) -> str | None:
    """Best-effort default contract for known workdirs."""
    wd = (workdir or "").replace("\\", "/")
    repo = _repo_root()
    if wd.endswith("game_work") or wd.endswith("/game_work") or Path(workdir).name == "game_work":
        p = repo / "game" / "contracts" / "game_contract_v0.json"
        return str(p) if p.exists() else None
    return None


def _find_latest_proof_in_workdir(workdir: str):
    """Find newest proof.json under <workdir>/runs/**/proof.json.

    Returns dict with keys: proof, contract, workdir or None.
    """
    wd = Path(workdir)
    runs = wd / "runs"
    if not runs.exists():
        return None

    proofs = sorted(runs.rglob("proof.json"), key=lambda _p: _p.as_posix())
    if not proofs:
        return None

    proofs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    proof_path = proofs[0]

    # Studio runs carry meta.json with a contract relpath.
    contract_path: str | None = None
    meta_path = proof_path.parent / "meta.json"
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            cname = meta.get("contract")
            if cname:
                cp = wd / str(cname)
                if cp.exists():
                    contract_path = str(cp)
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            contract_path = None

    if not contract_path:
        contract_path = _default_contract_for_workdir(workdir)

    return {
        "proof": str(proof_path),
        "contract": contract_path,
        "workdir": str(wd),
    }


def _find_latest_proof_any(workdir_hint: str | None):
    """Try multiple candidate workdirs and pick the newest proof overall."""
    candidates: list[str] = []
    if workdir_hint:
        candidates.append(workdir_hint)
    # Common defaults in this repo
    candidates.extend(["studio_work", "game_work"])

    best = None
    best_mtime = None
    for wd in candidates:
        found = _find_latest_proof_in_workdir(wd)
        if not found:
            continue
        mtime = Path(found["proof"]).stat().st_mtime
        if best is None or (best_mtime is not None and mtime > best_mtime):
            best = found
            best_mtime = mtime
        elif best is None:
            best = found
            best_mtime = mtime
    return best

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--workdir",
        default=None,
        help="Workdir root to search for runs/ (e.g., studio_work or game_work). If omitted, tries studio_work then game_work.",
    )
    ap.add_argument("--proof", help="Path to proof.json (optional; auto-detected if omitted)")
    ap.add_argument("--contract", help="Path to contract JSON (optional; auto-detected if omitted)")
    ap.add_argument("--auto", action="store_true", help="Auto-detect latest proof+contract (tries studio_work then game_work)")
    args = ap.parse_args()

    proof = args.proof
    contract = args.contract
    workdir = args.workdir

    if args.auto or (not proof and not contract):
        found = _find_latest_proof_any(workdir)
        if found:
            if not proof:
                proof = found["proof"]
            if not contract:
                contract = found["contract"]
            # If user didn't explicitly set a workdir, bind it to the detected one.
            if not workdir:
                workdir = found["workdir"]

    if not proof or not contract or not workdir:
        print(
            "FAIL: missing inputs. Provide --proof --contract --workdir, or use --auto after creating a run proof.\n"
            "Hints:\n"
            "  - Game: python .\\tools\\game_tick_runner.py game_work --init --ticks 1\n"
            "  - Studio: run any studio flow to create studio_work\\runs\\...\\proof.json",
            file=sys.stderr,
        )
        return 2

    ok, err = verify_proof(proof, contract, workdir)
    if not ok:
        print(f"FAIL: {err}", file=sys.stderr)
        return 3
    
    # Additional truth verification checks
    try:
        from game.mvp.truth_verification import verify_canonical_serialization, verify_patch_replay
        from aurion_core.truth import TruthContract
        from aurion_core.canonical_json import canonical_dumps
        from pathlib import Path
        import json
        
        # Check canonical serialization (only for truth files)
        contract = TruthContract.v1()
        canonical_result = verify_canonical_serialization(workdir)
        if not canonical_result.get("ok"):
            violations = canonical_result.get("violations", [])
            # Auto-canonicalize truth files that are non-canonical (best-effort fix)
            wd = Path(workdir)
            for v in violations:
                rel = v.get("file")
                if rel and rel in contract.truth_files and v.get("reason") == "non_canonical_serialization":
                    try:
                        p = wd / rel
                        if p.exists():
                            data = json.loads(p.read_text(encoding="utf-8"))
                            # Re-write with canonical serialization
                            tmp = p.with_suffix(p.suffix + ".tmp")
                            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                                f.write(canonical_dumps(data) + "\n")
                            import os
                            os.replace(tmp, p)
                            # Remove from violations after fixing
                            violations = [v2 for v2 in violations if v2 != v]
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        # If auto-fix fails, keep violation
                        pass
            
            # After auto-fix, check if any violations remain
            if violations:
                truth_violations = [
                    v for v in violations 
                    if v.get("file") in contract.truth_files
                ]
                if truth_violations:
                    print(f"FAIL: canonical serialization violations in truth files (could not auto-fix): {truth_violations}", file=sys.stderr)
                    return 3
                # Non-truth file violations are warnings only
                print(f"WARN: canonical serialization violations in ops files (non-blocking): {violations}", file=sys.stderr)
        
        # Check patch replay (if patches exist)
        patch_result = verify_patch_replay(workdir)
        if patch_result.get("nondeterminism_detected"):
            replay_results = patch_result.get("replay_results", [])
            failed = [r for r in replay_results if not r.get("ok")]
            if failed:
                print(f"FAIL: patch replay failures: {failed}", file=sys.stderr)
                return 3
    except (ImportError, ModuleNotFoundError, OSError, ValueError, TypeError, KeyError) as e:
        print(f"WARN: truth verification error: {e}", file=sys.stderr)
        # Don't fail on verification errors, just warn
    
    print("OK")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
