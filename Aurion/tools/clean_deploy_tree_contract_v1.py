"""Clean online deploy tree contract (Online Operating Baseline, BLOK 6).

The working repo carries dev/audit cruft (pyc caches, runtime workdirs, .claude,
logs, tmp, secrets). That is fine for forensic audit but must NOT be copied 1:1
onto a VPS. This computes the CLEAN set of files for deploy, audits that the set
has no cache / runtime / secret artifacts, and confirms the deploy essentials
survive the pruning. With --materialize it copies the clean set to an out dir
OUTSIDE the repo and writes a per-file sha256 manifest.

Verdict: CLEAN_ONLINE_DEPLOY_TREE_PASS / CLEAN_ONLINE_DEPLOY_TREE_FAIL.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

# Directory names pruned anywhere in the tree.
_EXCL_DIR_NAMES = {
    "__pycache__", ".pytest_cache", ".git", ".claude", ".idea", ".vscode",
    "node_modules", ".venv", "venv", "tmp", "logs", "timeout", "queue",
    "_auth", "sd_runs", "_aurion_work_root",
}
# Top-level-ish directory-name prefixes pruned (runtime workdirs / scratch).
_EXCL_DIR_PREFIXES = ("_tmp", "_wr", "tmp_", "workdir", "_scoreboard", "game_work_world")
_EXCL_SUFFIXES = (".pyc", ".pyo", ".pyd", ".log", ".bak")
_EXCL_EXACT = {".env"}

# Patterns that must NOT appear in the final clean set (independent re-check).
_FORBIDDEN_SUBSTR = ("__pycache__/", "/tmp/", "/logs/", ".pytest_cache/",
                     "/.claude/", "_aurion_work_root/")

_ESSENTIAL = (
    "deploy/linux/Caddyfile",
    "deploy/linux/systemd/aurion-game.service",
    "deploy/linux/systemd/aurion-studio.service",
    "deploy/.env.production",
    "tools/aurion_online_ready_gate_v2.py",
    "tools/aurion_online_smoke_v2.py",
    "tools/local_reverse_proxy_v1.py",
    "aurion_web/index.html",
    "pyproject.toml",
)


def _excluded(rel: str) -> bool:
    parts = rel.split("/")
    for part in parts[:-1]:
        if part in _EXCL_DIR_NAMES or any(part.startswith(p) for p in _EXCL_DIR_PREFIXES):
            return True
    name = parts[-1]
    if name in _EXCL_EXACT or any(name.endswith(s) for s in _EXCL_SUFFIXES):
        return True
    return False


def included_files(repo_root: Path) -> list[str]:
    """Deterministic clean deploy file set (relative posix), excluded cruft pruned."""
    out: list[str] = []
    base = str(repo_root)
    for dirpath, dirnames, filenames in os.walk(base):
        keep = []
        for d in sorted(dirnames):
            if d in _EXCL_DIR_NAMES or any(d.startswith(p) for p in _EXCL_DIR_PREFIXES):
                continue
            keep.append(d)
        dirnames[:] = keep
        rel_dir = os.path.relpath(dirpath, base).replace(os.sep, "/")
        for f in sorted(filenames):
            rel = f if rel_dir == "." else f"{rel_dir}/{f}"
            if _excluded(rel):
                continue
            out.append(rel)
    return sorted(out)


def audit(repo_root: Path) -> dict[str, Any]:
    files = included_files(repo_root)
    fileset = set(files)
    offenders = [rel for rel in files
                 if any(s in ("/" + rel + "/") for s in _FORBIDDEN_SUBSTR)
                 or rel.endswith(".pyc") or rel.split("/")[-1] == ".env"]
    missing = [e for e in _ESSENTIAL if e not in fileset]
    ok = not offenders and not missing and len(files) > 100
    return {
        "schema": "clean_deploy_tree_contract_v1",
        "ok": ok,
        "verdict": "CLEAN_ONLINE_DEPLOY_TREE_PASS" if ok else "CLEAN_ONLINE_DEPLOY_TREE_FAIL",
        "file_count": len(files),
        "offenders": offenders[:20],
        "essentials_missing": missing,
    }


def build_manifest(repo_root: Path) -> dict[str, Any]:
    entries = []
    total = 0
    for rel in included_files(repo_root):
        data = (repo_root / rel).read_bytes()
        entries.append({"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
        total += len(data)
    tree = hashlib.sha256(
        "\n".join(f"{e['path']}:{e['sha256']}" for e in entries).encode("utf-8")
    ).hexdigest()
    return {"schema": "clean_deploy_manifest_v1", "tree_sha256": tree,
            "file_count": len(entries), "total_bytes": total, "files": entries}


def materialize(repo_root: Path, out_dir: Path) -> dict[str, Any]:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for rel in included_files(repo_root):
        dst = out_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo_root / rel, dst)
    manifest = build_manifest(repo_root)
    (out_dir / "_deploy_manifest.json").write_text(canonical_dumps(manifest) + "\n", encoding="utf-8")
    (out_dir.parent / (out_dir.name + ".sha256")).write_text(manifest["tree_sha256"] + "\n", encoding="utf-8")
    return manifest


def run_contract(*, report_path: Path) -> dict[str, Any]:
    doc = audit(ROOT)
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    print(f"  {doc['verdict']}  files={doc['file_count']} "
          f"offenders={len(doc['offenders'])} missing={doc['essentials_missing']}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--materialize", default=None,
                   help="copy the clean tree to this dir (default: ../dist/aurion_online_deploy_tree)")
    p.add_argument("--report", default=str(ROOT / "reports" / "clean_deploy_tree.json"))
    a = p.parse_args()
    out = run_contract(report_path=guard_repo_write(Path(a.report).resolve()))
    if a.materialize is not None or out["ok"]:
        target = Path(a.materialize) if a.materialize else (ROOT.parent / "dist" / "aurion_online_deploy_tree")
        if a.materialize is not None:
            m = materialize(ROOT, target.resolve())
            print(f"  materialized {m['file_count']} files -> {target}  tree={m['tree_sha256'][:16]}", flush=True)
    sys.exit(0 if out["ok"] else 1)
