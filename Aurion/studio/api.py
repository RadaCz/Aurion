
"""
Studio API (UI-ready, deterministic, file-based)

- list_orders(workdir): returns sorted list of orders with status
- list_runs(workdir, order_id): returns sorted runs by stage and run_id
- latest_run(workdir, order_id, stage=None): returns latest run record (lexicographic)
- export_run_bundle(workdir, order_id, stage, run_id, out_zip): creates deterministic zip bundle

Deterministic rules:
- sorted directory traversal
- zip uses fixed timestamps (1980-01-01) for all entries
"""
import os, json, zipfile, hashlib
from studio.deliverables import record_deliverable
from pathlib import Path
from aurion_core.canonical_json import canonical_dumps

FIXED_ZIP_DT = (1980, 1, 1, 0, 0, 0)


def _append_studio_cleanup_audit(*, work_root: str, code: str, error: str, path: str) -> None:
    """Append studio cleanup audit event to SSOT log (MVP 1.0 REAL LOCKDOWN).
    
    Writes to work_root/.aurion/logs/studio_bundle_cleanup_errors.jsonl
    """
    audit_path = Path(work_root) / ".aurion" / "logs" / "studio_bundle_cleanup_errors.jsonl"
    try:
        audit_path.parent.mkdir(parents=True, exist_ok=True)
        event = {
            "code": code,
            "path": path,
            "error": error,
        }
        with open(audit_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(canonical_dumps(event) + "\n")
    except (OSError, UnicodeDecodeError, ValueError, TypeError):
        # Last resort: can't write audit, but don't crash
        return


def _read_json(path):
    # Accept UTF-8 with optional BOM (common on Windows PowerShell).
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)

def list_orders(workdir):
    orders_dir = os.path.join(workdir, "orders")
    if not os.path.isdir(orders_dir):
        return []
    out = []
    for fn in sorted(os.listdir(orders_dir)):
        if not fn.lower().endswith(".json"):
            continue
        p = os.path.join(orders_dir, fn)
        try:
            o = _read_json(p)
            out.append({"order_id": o.get("order_id") or os.path.splitext(fn)[0], "status": o.get("status", "NEW")})
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
            out.append({"order_id": os.path.splitext(fn)[0], "status": "UNREADABLE"})
    return out

def _runs_root(workdir, order_id):
    return os.path.join(workdir, "runs", "orders", order_id)

def list_runs(workdir, order_id):
    root = _runs_root(workdir, order_id)
    if not os.path.isdir(root):
        return []
    items = []
    for stage in sorted(os.listdir(root)):
        sp = os.path.join(root, stage)
        if not os.path.isdir(sp):
            continue
        for run_id in sorted(os.listdir(sp)):
            rp = os.path.join(sp, run_id)
            meta = os.path.join(rp, "meta.json")
            proof = os.path.join(rp, "proof.json")
            items.append({
                "stage": stage,
                "run_id": run_id,
                "path": rp,
                "has_meta": os.path.exists(meta),
                "has_proof": os.path.exists(proof),
            })
    return items

def latest_run(workdir, order_id, stage=None):
    runs = list_runs(workdir, order_id)
    if stage is not None:
        runs = [r for r in runs if r["stage"] == stage]
    if not runs:
        return None
    # deterministic: max by (stage, run_id) lexicographically
    runs_sorted = sorted(runs, key=lambda r: (r["stage"], r["run_id"]))
    return runs_sorted[-1]

def _zip_write_file(zf, arcname, src_path):
    with open(src_path, "rb") as f:
        data = f.read()
    zi = zipfile.ZipInfo(arcname.replace("\\","/"), date_time=FIXED_ZIP_DT)
    zi.compress_type = zipfile.ZIP_DEFLATED
    zf.writestr(zi, data)

def export_run_bundle(workdir, order_id, stage, run_id, out_zip):
    """
    Bundle includes:
      - run meta.json, proof.json
      - order json
      - payment json (if exists)
      - outputs demo/full json if exist
      - audit.json (if exists)

    Returns sha256 of the zip bytes.
    """
    # Cleanup __pycache__ and .pytest_cache before bundling (deterministic, clean release)
    import shutil
    proj_root = os.path.join(workdir, "outputs", order_id, "project")
    if os.path.isdir(proj_root):
        for root, dirs, fnames in os.walk(proj_root):
            # Remove __pycache__ and .pytest_cache directories
            dirs_to_remove = [d for d in dirs if d in ("__pycache__", ".pytest_cache")]
            for d in dirs_to_remove:
                d_path = os.path.join(root, d)
                try:
                    shutil.rmtree(d_path, ignore_errors=True)
                except (OSError, ValueError, TypeError) as e:
                    # Audit cleanup failures (no silent pass)
                    _append_studio_cleanup_audit(
                        work_root=workdir,
                        code="STUDIO_CLEANUP_REMOVE_FAIL",
                        error=str(e),
                        path=d_path,
                    )
            # Remove from dirs list to prevent traversal
            dirs[:] = [d for d in dirs if d not in dirs_to_remove]

    run_path = os.path.join(_runs_root(workdir, order_id), stage, run_id)
    if not os.path.isdir(run_path):
        raise FileNotFoundError(run_path)

    files = []

    # Canonical verification files at ZIP root (expected by bundle_verify)
    contract_root = os.path.join(workdir, "contract.json")
    if os.path.exists(contract_root):
        files.append(("contract.json", contract_root))

    proof_root = os.path.join(workdir, "proof.json")
    if os.path.exists(proof_root):
        files.append(("proof.json", proof_root))
    # run files
    for rel in ["meta.json", "proof.json"]:
        p = os.path.join(run_path, rel)
        if os.path.exists(p):
            files.append((f"run/{rel}", p))

    # core studio artifacts
    order_p = os.path.join(workdir, "orders", f"{order_id}.json")
    if os.path.exists(order_p):
        files.append((f"workdir/orders/{order_id}.json", order_p))

    pay_p = os.path.join(workdir, "payments", f"{order_id}.json")
    if os.path.exists(pay_p):
        files.append((f"workdir/payments/{order_id}.json", pay_p))

    for rel_out in [f"outputs/{order_id}/demo.json", f"outputs/{order_id}/full.json"]:
        p = os.path.join(workdir, rel_out)
        if os.path.exists(p):
            files.append((f"workdir/{rel_out}", p))

    # Optional generated project scaffold (FULL deliverable)
    proj_root = os.path.join(workdir, "outputs", order_id, "project")
    if os.path.isdir(proj_root):
        # Cleanup __pycache__ and .pytest_cache before bundling (deterministic, clean release)
        import shutil
        for root, dirs, fnames in os.walk(proj_root):
            # Remove __pycache__ and .pytest_cache directories
            dirs_to_remove = [d for d in dirs if d in ("__pycache__", ".pytest_cache")]
            for d in dirs_to_remove:
                d_path = os.path.join(root, d)
                try:
                    shutil.rmtree(d_path, ignore_errors=True)
                except (OSError, ValueError, TypeError) as e:
                    # Audit cleanup failures (no silent pass)
                    _append_studio_cleanup_audit(
                        work_root=workdir,
                        code="STUDIO_CLEANUP_REMOVE_FAIL",
                        error=str(e),
                        path=d_path,
                    )
            # Remove from dirs list to prevent traversal
            dirs[:] = [d for d in dirs if d not in dirs_to_remove]
            dirs.sort()
            for fname in sorted(fnames):
                src = os.path.join(root, fname)
                rel = os.path.relpath(src, workdir).replace("\\", "/")
                files.append((f"workdir/{rel}", src))

    audit_p = os.path.join(workdir, "audit.json")
    if os.path.exists(audit_p):
        files.append(("workdir/audit.json", audit_p))

    # deterministic ordering by arcname
    files = sorted(files, key=lambda t: t[0])

    os.makedirs(os.path.dirname(out_zip) or ".", exist_ok=True)
    with zipfile.ZipFile(out_zip, "w") as zf:
        for arc, src in files:
            _zip_write_file(zf, arc, src)
        
        # Add README.md (Studio UX polish)
        try:
            from studio.tools.readme_generator import generate_readme
            
            # Load order data
            order_data = None
            order_p = os.path.join(workdir, "orders", f"{order_id}.json")
            if os.path.exists(order_p):
                try:
                    order_data = _read_json(order_p)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                    pass
            
            # Load demo/full data
            demo_data = None
            full_data = None
            demo_p = os.path.join(workdir, "outputs", order_id, "demo.json")
            full_p = os.path.join(workdir, "outputs", order_id, "full.json")
            if os.path.exists(demo_p):
                try:
                    demo_data = _read_json(demo_p)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                    pass
            if os.path.exists(full_p):
                try:
                    full_data = _read_json(full_p)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                    pass
            
            readme_content = generate_readme(
                order_id=order_id,
                stage=stage,
                run_id=run_id,
                order_data=order_data,
                demo_data=demo_data,
                full_data=full_data,
            )
            
            zi = zipfile.ZipInfo("README.md", date_time=FIXED_ZIP_DT)
            zf.writestr(zi, readme_content.encode("utf-8"))
        except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError):
            # README generation is optional, don't fail bundle creation
            pass

    # return sha256 of zip
    with open(out_zip, "rb") as f:
        b = f.read()
    digest = hashlib.sha256(b).hexdigest()

    # record deliverable (append-only, no timestamps)
    try:
        record_deliverable(
            workdir,
            order_id=order_id,
            stage=stage,
            run_id=run_id,
            sha256=digest,
            zip_relpath=os.path.relpath(out_zip, workdir),
            key_files=[arc for arc, _ in files],
            kind="bundle",
        )
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        # export must remain functional even if manifest fails
        pass

    return digest
