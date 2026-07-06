from __future__ import annotations

"""Game Export End-to-End Proof V1.

Produces a deterministic, runtime proof that the Game Export HTTP endpoint
returns contract-compliant metadata and a deterministic export bundle.

Output:
  work_root/reports/game_export_e2e_proof.json

Determinism rules:
  - no timestamps
  - no random without explicit seed
  - canonical JSON serialization (sorted keys)
  - no port/host values stored in the report
"""

import hashlib
import json
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def _probe_ready(host: str, port: int) -> None:
    """Block until /api/health responds or fail.

    Intentionally avoids time-based sleeps.
    """

    import http.client

    last_err: Optional[BaseException] = None
    for _ in range(80):
        try:
            conn = http.client.HTTPConnection(host, port, timeout=1)
            try:
                conn.request("GET", "/api/health")
                resp = conn.getresponse()
                _ = resp.read()
                if resp.status == 200:
                    return
            finally:
                conn.close()
        except (OSError, http.client.HTTPException) as e:
            last_err = e
            continue

    raise AssertionError(f"Game API server did not become ready on {host}:{port}; last_err={last_err!r}")


def _start_server(*, work_root: Path, repo_root: Path) -> Tuple[object, int, object]:
    """Start the Game API server.

    Returns (httpd, port, thread).
    """

    import threading

    from clients.game_api.service import _ServerConfig, create_server

    cfg = _ServerConfig(workdir=str(work_root), web_root=None)
    httpd, port = create_server(cfg, host="127.0.0.1", port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    _probe_ready("127.0.0.1", port)
    return httpd, port, t


def _derive_safe_work_root(*, repo_root: Path, requested_work_root: Path) -> Path:
    """Derive a deterministic work_root for HTTP server execution.

    The HTTP layer rejects a work_root that is inside the repo_root.
    In local dev, users often run with work_root="_aurion_work_root" inside the repo.
    For an E2E proof, we want to exercise the HTTP handler in its intended mode
    (work_root outside repo), while keeping the proof deterministic.

    Determinism contract:
      - derived path depends only on (repo_root.parent, requested_work_root.name)
      - no random, no timestamps
      - path is NOT embedded into the report
    """

    repo_r = repo_root.resolve()
    req_r = requested_work_root.resolve()
    # Default: use requested root if already safe.
    if (req_r != repo_r) and (repo_r not in req_r.parents):
        return requested_work_root
    # Safe sibling next to the repo folder.
    parent = repo_r.parent
    name = str(requested_work_root.name) + "__e2e"
    return (parent / name)


def _copy_tree_deterministic(*, src: Path, dst: Path, rel_paths: list[str]) -> None:
    """Copy a set of relative paths from src to dst deterministically."""

    for rel in sorted(rel_paths):
        s = src / rel
        if not s.exists():
            continue
        if s.is_dir():
            # Create the directory and copy its files recursively.
            for p in sorted(s.rglob("*"), key=lambda x: x.as_posix()):
                if p.is_dir():
                    continue
                rel2 = p.relative_to(src).as_posix()
                d2 = dst / rel2
                d2.parent.mkdir(parents=True, exist_ok=True)
                d2.write_bytes(p.read_bytes())
            continue
        d = dst / rel
        d.parent.mkdir(parents=True, exist_ok=True)
        d.write_bytes(s.read_bytes())


def _prepare_safe_work_root(*, repo_root: Path, requested_work_root: Path, safe_work_root: Path) -> None:
    """Prepare the safe work root by mirroring required artifacts.

    The E2E proof server must see the same exported bundle and reports as the main
    work_root, but the directory itself must be outside the repo root.
    """

    # Clear only the known subtrees we will recreate.
    for rel in ("reports", "exports", "game", ".aurion"):
        p = safe_work_root / rel
        if p.is_file():
            p.unlink()
        if p.is_dir():
            for f in sorted(p.rglob("*"), key=lambda x: x.as_posix(), reverse=True):
                if f.is_file():
                    f.unlink()
                elif f.is_dir():
                    try:
                        f.rmdir()
                    except OSError:
                        pass
            try:
                p.rmdir()
            except OSError:
                pass

    safe_work_root.mkdir(parents=True, exist_ok=True)
    _copy_tree_deterministic(
        src=requested_work_root,
        dst=safe_work_root,
        rel_paths=[
            "reports",
            "exports",
            "game/out",
            ".aurion/status",
            ".aurion/cache",
        ],
    )


def export_game_export_e2e_proof(*, repo_root: Path, work_root: Path, seed: int) -> Path:
    work_root.mkdir(parents=True, exist_ok=True)
    (work_root / ".aurion" / "status").mkdir(parents=True, exist_ok=True)

    endpoint_contract_path = repo_root / "game" / "contracts" / "game_export_endpoint_contract_v1.json"
    export_contract_path = repo_root / "game" / "contracts" / "game_export_contract_v1.json"
    tool_path = repo_root / "tools" / "game_export_e2e_proof.py"

    endpoint_contract_sha256 = _sha256_file(endpoint_contract_path) if endpoint_contract_path.is_file() else ""
    export_contract_sha256 = _sha256_file(export_contract_path) if export_contract_path.is_file() else ""
    tool_sha256 = _sha256_file(tool_path) if tool_path.is_file() else ""

    out = work_root / "reports" / "game_export_e2e_proof.json"
    out.parent.mkdir(parents=True, exist_ok=True)

    httpd = None
    t = None
    port = None
    try:
        safe_root = _derive_safe_work_root(repo_root=repo_root, requested_work_root=work_root)
        if safe_root.resolve() != work_root.resolve():
            _prepare_safe_work_root(repo_root=repo_root, requested_work_root=work_root, safe_work_root=safe_root)
        else:
            safe_root = work_root

        httpd, port, t = _start_server(work_root=safe_root, repo_root=repo_root)
        url = f"http://127.0.0.1:{int(port)}/api/game/export?stage=MVP_READY&latest=1"

        b1 = urllib.request.urlopen(url, timeout=10).read()
        b2 = urllib.request.urlopen(url, timeout=10).read()

        bytes_equal = (b1 == b2)
        response_bytes_sha256 = _sha256_bytes(b1)

        obj = None
        try:
            obj = json.loads(b1.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
            obj = None

        reason = ""
        endpoint_ok = False
        bundle_sha256 = ""
        bundle_path = ""

        if not bytes_equal:
            reason = "response_bytes_drift"
        elif not isinstance(obj, dict):
            reason = "invalid_json"
        else:
            bundle_path = str(obj.get("bundle_path") or "")
            bundle_sha256 = str(obj.get("bundle_sha256") or "")
            stage = str(obj.get("stage") or "")
            schema = str(obj.get("schema") or "")

            if schema != "game_export_response_v1":
                reason = "schema_mismatch"
            elif stage != "MVP_READY":
                reason = "stage_mismatch"
            elif not bundle_path or "\\" in bundle_path or Path(bundle_path).is_absolute():
                reason = "bundle_path_invalid"
            else:
                # The HTTP server may run from a derived safe root (outside repo_root).
                bundle_disk = safe_root / bundle_path
                if not bundle_disk.is_file():
                    reason = "bundle_missing"
                else:
                    disk_sha = _sha256_file(bundle_disk)
                    if not bundle_sha256 or disk_sha != bundle_sha256:
                        reason = "bundle_sha_mismatch"
                    else:
                        endpoint_ok = True

        # Inputs hash: contract + tool + response bytes sha + bundle sha (all stable)
        inputs_obj: Dict[str, str] = {
            "endpoint_contract_sha256": str(endpoint_contract_sha256),
            "export_contract_sha256": str(export_contract_sha256),
            "tool_sha256": str(tool_sha256),
            "response_bytes_sha256": str(response_bytes_sha256),
            "bundle_sha256": str(bundle_sha256),
            "stage": "MVP_READY",
            "seed": str(int(seed)),
        }
        inputs_hash = _sha256_bytes(canonical_dumps(inputs_obj).encode("utf-8"))

        payload: Dict[str, Any] = {
            "schema": "game_export_e2e_proof_v1",
            "ok": bool(endpoint_ok),
            "endpoint_ok": bool(endpoint_ok),
            "reason": str(reason),
            "seed": int(seed),
            "response_bytes_sha256": str(response_bytes_sha256),
            "bundle_sha256": str(bundle_sha256),
            "bundle_path": str(bundle_path),
            "inputs_hash": str(inputs_hash),
            "generated_by": "tools/game_export_e2e_proof.py",
            "schema_version": 1,
        }
        out.write_text(canonical_dumps(payload), encoding="utf-8")
        return out
    except (OSError, ValueError, TypeError, RuntimeError, urllib.error.URLError):
        inputs_obj = {
            "endpoint_contract_sha256": str(endpoint_contract_sha256),
            "export_contract_sha256": str(export_contract_sha256),
            "tool_sha256": str(tool_sha256),
            "stage": "MVP_READY",
            "seed": str(int(seed)),
        }
        inputs_hash = _sha256_bytes(canonical_dumps(inputs_obj).encode("utf-8"))
        payload = {
            "schema": "game_export_e2e_proof_v1",
            "ok": False,
            "endpoint_ok": False,
            "reason": "collector_failed",
            "seed": int(seed),
            "response_bytes_sha256": "",
            "bundle_sha256": "",
            "bundle_path": "",
            "inputs_hash": str(inputs_hash),
            "generated_by": "tools/game_export_e2e_proof.py",
            "schema_version": 1,
        }
        out.write_text(canonical_dumps(payload), encoding="utf-8")
        return out
    finally:
        if httpd is not None:
            try:
                httpd.shutdown()
            except (OSError, RuntimeError, ValueError):
                pass
            try:
                httpd.server_close()
            except (OSError, RuntimeError, ValueError):
                pass
        if t is not None:
            try:
                t.join(timeout=2.0)
            except (OSError, RuntimeError, ValueError):
                pass


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Export Game Export E2E proof report")
    p.add_argument("--work-root", required=True)
    p.add_argument("--seed", type=int, default=1)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_export_e2e_proof(repo_root=repo_root, work_root=work_root, seed=int(args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
