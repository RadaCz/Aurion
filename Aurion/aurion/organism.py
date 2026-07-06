"""Aurion Organism Orchestrator (single entrypoint).

This is a conservative orchestration layer that formalizes:
  - truth_hash + epoch_log
  - verify gate (replay/proof)
  - ops/status reporting
  - patch queue + backlog stubs (future expansion)

It does NOT change existing game logic in v9.
It provides the scaffolding so the organism can evolve without mixing truth/ops/UI.

Usage:
  python -m aurion.organism --bootstrap --workdir <path>
  python -m aurion.organism --verify   --workdir <path>
  python -m aurion.organism --run      --workdir <path>
  python -m aurion.organism --release-gate --workdir <path>
  python -m aurion.organism --recover --workdir <path>
  python -m aurion.organism --freeze  --workdir <path> --reason <text>
"""

from __future__ import annotations

import argparse
import json
import time
import subprocess
import sys
import os
import signal
import urllib.request
import urllib.error
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps
from aurion_core.truth import (
    truth_hash,
    next_epoch_id,
    append_epoch,
    TruthContract,
    snapshot_truth,
    restore_truth_from_snapshot,
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _api_cmd(workdir: Path, host: str, port: int, web_root: Optional[Path]) -> list[str]:
    cmd = [sys.executable, "-m", "clients.game_api.service", "--workdir", str(workdir), "--host", host, "--port", str(int(port))]
    if web_root is not None:
        cmd += ["--web-root", str(web_root)]
    return cmd


def _ticker_cmd(workdir: Path, interval_s: int) -> list[str]:
    return [sys.executable, "-m", "clients.ticker.ticker_service", str(workdir), "--interval-seconds", str(int(interval_s))]


def _ui_cmd(host: str, port: int, static_dir: Path) -> list[str]:
    # A tiny ops-only static server for the Web UI. This must never touch truth.
    return [
        sys.executable,
        "-m",
        "http.server",
        str(int(port)),
        "--bind",
        str(host),
        "--directory",
        str(static_dir),
    ]


def _studio_cmd(workdir: Path, host: str, port: int) -> list[str]:
    return [sys.executable, "-m", "studio.http_api_cli", str(workdir), "--host", host, "--port", str(int(port))]

def _start_stack(
    workdir: Path,
    api_host: str,
    api_port: int,
    with_webui: bool,
    tick_interval_s: int,
    *,
    with_studio: bool = False,
    studio_host: str = "127.0.0.1",
    studio_port: int = 8080,
    with_ui_server: bool = False,
    ui_host: str = "127.0.0.1",
    ui_port: int = 8099,
) -> dict:
    """Start child services (API + ticker) and return a process map.

    This is ops-level orchestration only; it must never affect truth determinism.
    """
    repo = _repo_root()
    web_root = (repo / "clients" / "telegram_mini_app" / "static").resolve() if with_webui else None
    ui_dir = (repo / "clients" / "telegram_mini_app" / "static").resolve()
    procs: dict[str, subprocess.Popen] = {}
    cmds: dict[str, list[str]] = {}
    # IMPORTANT: never pipe stdout/stderr indefinitely in a long-running supervisor.
    # Pipes can fill and deadlock the child. Write logs to ops/logs instead.
    log_dir = workdir / "ops" / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print(f"[AURION][OPS_WARN] mkdir_failed path={log_dir} err={e!r}")
    log_paths: dict[str, str] = {}
    log_files: dict[str, Any] = {}

    api_cmd = _api_cmd(workdir, api_host, api_port, web_root)
    api_log = open(log_dir / "api.log", "a", encoding="utf-8")
    log_paths["api"] = str(log_dir / "api.log")
    log_files["api"] = api_log
    api = subprocess.Popen(api_cmd, cwd=str(repo), stdout=api_log, stderr=subprocess.STDOUT, text=True)
    procs["api"] = api
    cmds["api"] = api_cmd

    ticker_cmd = _ticker_cmd(workdir, tick_interval_s)
    ticker_log = open(log_dir / "ticker.log", "a", encoding="utf-8")
    log_paths["ticker"] = str(log_dir / "ticker.log")
    log_files["ticker"] = ticker_log
    ticker = subprocess.Popen(ticker_cmd, cwd=str(repo), stdout=ticker_log, stderr=subprocess.STDOUT, text=True)
    procs["ticker"] = ticker
    cmds["ticker"] = ticker_cmd

    if with_studio:
        studio_cmd = _studio_cmd(workdir, studio_host, studio_port)
        studio_log = open(log_dir / "studio.log", "a", encoding="utf-8")
        log_paths["studio"] = str(log_dir / "studio.log")
        log_files["studio"] = studio_log
        studio = subprocess.Popen(studio_cmd, cwd=str(repo), stdout=studio_log, stderr=subprocess.STDOUT, text=True)
        procs["studio"] = studio
        cmds["studio"] = studio_cmd

    if with_ui_server:
        ui_cmd = _ui_cmd(ui_host, ui_port, ui_dir)
        ui_log = open(log_dir / "ui.log", "a", encoding="utf-8")
        log_paths["ui"] = str(log_dir / "ui.log")
        log_files["ui"] = ui_log
        ui_proc = subprocess.Popen(ui_cmd, cwd=str(repo), stdout=ui_log, stderr=subprocess.STDOUT, text=True)
        procs["ui"] = ui_proc
        cmds["ui"] = ui_cmd

    return {
        "api_host": api_host,
        "api_port": api_port,
        "with_webui": with_webui,
        "tick_interval_s": tick_interval_s,
        "studio_host": studio_host,
        "studio_port": int(studio_port),
        "ui_host": ui_host,
        "ui_port": int(ui_port),
        "with_ui_server": bool(with_ui_server),
        "pids": {k: v.pid for k, v in procs.items()},
        "cmds": cmds,
        "log_paths": log_paths,
        "log_files": log_files,
        "procs": procs,
        "restart": {"api": 0, "ticker": 0, "studio": 0, "ui": 0},
    }


def _maybe_restart_stack(workdir: Path, stack: dict, policy: dict) -> None:
    """Ops-level supervisor: if a child exited, restart it.

    IMPORTANT: This must never affect truth (only ops). Restarts are best-effort.
    """
    procs = stack.get("procs") or {}
    cmds = stack.get("cmds") or {}
    log_paths = stack.get("log_paths") or {}
    log_files = stack.get("log_files") or {}
    rest = stack.get("restart") or {}
    # Deterministic restart tracking: no wall-clock timestamps.
    rest_events = stack.get("restart_events") or {}
    restart_seq = int(stack.get("restart_seq") or 0)
    repo = _repo_root()

    max_restarts = int(policy.get("max_service_restarts", 3))
    crash_window_restarts = int(policy.get("crash_window_restarts", max_restarts))
    backoff = policy.get("restart_backoff_seconds", [1, 2, 4, 8, 10])
    freeze_on_loop = bool(policy.get("freeze_on_crash_loop", True))
    crash_loop = False
    crash_loop_services: list[str] = []

    restarted: dict[str, Any] = {}
    for name, p in list(procs.items()):
        if p is None:
            continue
        rc = p.poll()
        if rc is None:
            continue
        cnt = int(rest.get(name, 0))
        # Track restart events deterministically (sequence numbers).
        seq_list = list(rest_events.get(name, []))
        seq_list.append(restart_seq + 1)
        # Keep only the last crash_window_restarts events.
        if crash_window_restarts > 0 and len(seq_list) > crash_window_restarts:
            seq_list = seq_list[-crash_window_restarts:]
        rest_events[name] = seq_list
        restart_seq += 1
        if cnt >= max_restarts:
            restarted[name] = {"action": "give_up", "exit_code": rc, "restarts": cnt}
            if freeze_on_loop and len(rest_events.get(name, [])) >= max_restarts:
                crash_loop = True
                crash_loop_services.append(name)
            continue
        cmd = cmds.get(name)
        if not isinstance(cmd, list) or not cmd:
            restarted[name] = {"action": "no_cmd", "exit_code": rc, "restarts": cnt}
            continue
        # Re-open log file for the restarted child.
        # Deterministic backoff policy: compute suggested backoff, but do not sleep.
        b = 0
        try:
            bi = int(rest.get(name, 0))
            if isinstance(backoff, list) and backoff:
                b = backoff[min(max(bi, 0), len(backoff)-1)]
            else:
                b = 0
        except (TypeError, ValueError) as e:
            print(f"[AURION][OPS_WARN] restart_backoff_parse_failed service={name} err={e!r}")
            b = 0
        log_path = log_paths.get(name)
        log_fh = None
        try:
            if isinstance(log_path, str) and log_path:
                log_fh = open(log_path, "a", encoding="utf-8")
        except OSError as e:
            print(f"[AURION][OPS_WARN] reopen_log_failed service={name} path={log_path!r} err={e!r}")
            log_fh = None
        if log_fh is None:
            np = subprocess.Popen(cmd, cwd=str(repo), stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, text=True)
        else:
            log_files[name] = log_fh
            np = subprocess.Popen(cmd, cwd=str(repo), stdout=log_fh, stderr=subprocess.STDOUT, text=True)
        procs[name] = np
        rest[name] = cnt + 1
        restarted[name] = {"action": "restarted", "exit_code": rc, "restarts": int(rest[name]), "pid": np.pid, "suggested_backoff_seconds": b}

    stack["restart"] = rest
    stack["restart_events"] = rest_events
    stack["restart_seq"] = restart_seq
    if crash_loop:
        stack["crash_loop"] = True
        stack["crash_loop_services"] = crash_loop_services

    if restarted:
        # Persist supervisor state into ops (excluded from truth).
        try:
            (workdir/"ops"/"services_state.json").write_text(
                canonical_dumps({"schema": "ops_services_state_v1", "restarted": restarted}) + "\n",
                encoding="utf-8",
            )
        except OSError as e:
            print(f"[AURION][OPS_WARN] write_services_state_failed err={e!r}")


def _terminate_proc(p: subprocess.Popen, grace_s: float = 2.0) -> None:
    try:
        if p.poll() is not None:
            return
        p.terminate()
        try:
            p.wait(timeout=float(grace_s))
        except subprocess.TimeoutExpired:
            p.kill()
    except (OSError, ValueError, RuntimeError) as e:
        print(f"[AURION][OPS_WARN] terminate_proc_failed err={e!r}")
        try:
            p.kill()
        except (OSError, ValueError, RuntimeError) as e2:
            print(f"[AURION][OPS_WARN] force_kill_failed err={e2!r}")


def _stop_stack(stack: dict) -> None:
    procs = stack.get("procs") or {}
    log_files = stack.get("log_files") or {}
    for name in ("ticker", "api", "studio", "ui"):
        p = procs.get(name)
        if p is not None:
            _terminate_proc(p)
    for name in ("api", "ticker", "studio", "ui"):
        fh = log_files.get(name)
        try:
            if fh is not None:
                fh.flush()
                fh.close()
        except (OSError, ValueError) as e:
            print(f"[AURION][OPS_WARN] close_log_failed service={name} err={e!r}")


def _http_get_json(url: str, timeout_s: float = 1.5) -> Optional[dict]:
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            data = resp.read()
        return json.loads(data.decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError, ValueError, OSError) as e:
        print(f"[AURION][OPS_WARN] http_get_json_failed url={url!r} err={e!r}")
        return None


def _collect_stack_health(stack: dict) -> dict:
    api_host = stack.get("api_host", "127.0.0.1")
    api_port = int(stack.get("api_port", 8098))
    api_health = _http_get_json(f"http://{api_host}:{api_port}/api/health") or {}

    studio_host = stack.get("studio_host", "127.0.0.1")
    studio_port = int(stack.get("studio_port", 8080))
    studio_health = _http_get_json(f"http://{studio_host}:{studio_port}/health") or {}

    ui_host = stack.get("ui_host", "127.0.0.1")
    ui_port = int(stack.get("ui_port", 8099))
    ui_ok = False
    if bool(stack.get("with_ui_server", False)):
        try:
            req = urllib.request.Request(f"http://{ui_host}:{ui_port}/", method="GET")
            with urllib.request.urlopen(req, timeout=1.0) as resp:
                ui_ok = (200 <= int(getattr(resp, "status", 200)) < 500)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            print(f"[AURION][OPS_WARN] ui_probe_failed err={e!r}")
            ui_ok = False

    return {
        "api": {"ok": bool(api_health), "health": api_health},
        "studio": {"ok": bool(studio_health), "health": studio_health},
        "ui": {"ok": bool(ui_ok), "host": ui_host, "port": int(ui_port)},
    }


from aurion_core.organism_policy import OrganismPolicy
from aurion_core.backlog_engine import scan_ops_reports, write_backlog_items
from aurion_core.autopatch import propose_for_all_auto_patch_items


def _read_json(p: Path) -> Dict[str, Any]:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
        print(f"[AURION][OPS_WARN] read_json_failed path={p} err={e!r}")
        return {}


def _ensure_dirs(workdir: Path) -> None:
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "ops").mkdir(parents=True, exist_ok=True)
    (workdir / "ops" / "approvals").mkdir(parents=True, exist_ok=True)
    (workdir / "truth_snapshots").mkdir(parents=True, exist_ok=True)
    (workdir / "patch_queue").mkdir(parents=True, exist_ok=True)
    (workdir / "backlog").mkdir(parents=True, exist_ok=True)
    (workdir / "ui_cache").mkdir(parents=True, exist_ok=True)
    # queue folders
    for q in ("proposed", "staged", "verified", "promoted", "rejected"):
        (workdir / "patch_queue" / q).mkdir(parents=True, exist_ok=True)
    (workdir / "backlog" / "items").mkdir(parents=True, exist_ok=True)


def _ensure_policy(workdir: Path) -> OrganismPolicy:
    """Ensure ops/policy.json exists (ops-only)."""
    pol_path = workdir / "ops" / "policy.json"
    pol = OrganismPolicy.default()
    pol.save_if_missing(pol_path)
    return OrganismPolicy.load(pol_path)


def _write_ops_status(workdir: Path, status: Dict[str, Any]) -> None:
    """Write ops/status.json with derived queue counts (ops-only)."""
    # Derived queue lengths
    try:
        pq = workdir / "patch_queue"
        backlog = workdir / "backlog" / "items"
        patch_counts = {}
        if pq.exists():
            for q in ("proposed", "staged", "verified", "promoted", "rejected"):
                d = pq / q
                if d.exists():
                    patch_counts[q] = len([p for p in d.iterdir() if p.is_file() and p.suffix == ".json"])
                else:
                    patch_counts[q] = 0
        status["queue"] = {
            "patches": patch_counts,
            "backlog": len([p for p in backlog.iterdir() if p.is_file() and p.suffix == ".json"]) if backlog.exists() else 0,
        }
    except OSError as e:
        print(f"[AURION][OPS_WARN] queue_count_failed err={e!r}")
        # Never fail status write because of queue counting
        status.setdefault("queue", {})
    p = workdir / "ops" / "status.json"
    p.write_text(json.dumps(status, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def bootstrap(workdir: Path) -> None:
    _ensure_dirs(workdir)
    _ensure_policy(workdir)
    # Minimal ops status
    th = truth_hash(workdir, TruthContract.v1())
    _write_ops_status(workdir, {
        "schema": "ops_status_v1",
        "last_ok_truth_hash": th,
        "last_ok_epoch_id": 0,
        "freeze_reason": None,
        "queue": {"patches": 0, "backlog": 0},
    })


def freeze(workdir: Path, reason: str) -> None:
    _ensure_dirs(workdir)
    _ensure_policy(workdir)
    st_path = workdir / "ops" / "status.json"
    current: Dict[str, Any] = {}
    if st_path.exists():
        try:
            current = json.loads(st_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
            print(f"[AURION][OPS_WARN] read_status_failed err={e!r}")
            current = {}
    current.setdefault("schema", "ops_status_v1")
    current["freeze_reason"] = reason or "manual_freeze"
    _write_ops_status(workdir, current)


def verify(workdir: Path) -> int:
    """Verify that current truth_hash is stable and log an epoch.

    v9 policy: verify is non-mutating; it writes proof to ops only.
    """
    _ensure_dirs(workdir)
    _ensure_policy(workdir)
    before = truth_hash(workdir, TruthContract.v1())
    after = truth_hash(workdir, TruthContract.v1())
    ok = (before == after)
    epoch_id = next_epoch_id(workdir) if ok else next_epoch_id(workdir)

    # Proof report (ops only)
    proof = {
        "schema": "truth_verify_report_v1",
        "ok": ok,
        "truth_hash": before,
    }
    (workdir / "ops" / "truth_verify_report.json").write_text(
        canonical_dumps(proof) + "\n",
        encoding="utf-8",
    )

    if ok:
        # Create/refresh snapshot for the last known OK truth.
        try:
            snapshot_truth(workdir, contract=TruthContract.v1(), truth_hash_value=after)
        except OSError as e:
            # Snapshot failures are ops-level and must not invalidate verify.
            print(f"[AURION][OPS_WARN] snapshot_failed err={e!r}")
        append_epoch(
            workdir,
            epoch_id=epoch_id,
            kind="verify",
            truth_hash_before=before,
            truth_hash_after=after,
            meta={"note": "hash stable within process"},
        )
        _write_ops_status(workdir, {
            "schema": "ops_status_v1",
            "last_ok_truth_hash": after,
            "last_ok_epoch_id": epoch_id,
            "freeze_reason": None,
        })
        return 0

    _write_ops_status(workdir, {
        "schema": "ops_status_v1",
        "last_ok_truth_hash": before,
        "last_ok_epoch_id": epoch_id - 1,
        "freeze_reason": "verify_failed",
        "last_error": "truth_hash changed inside verify()",
    })
    return 2


def release_gate(workdir: Path) -> int:
    """Run the release gate and write a machine report in ops/."""
    _ensure_dirs(workdir)
    _ensure_policy(workdir)
    report_path = workdir / "ops" / "release_gate_report.json"
    py = sys.executable
    rc = subprocess.run([
        py,
        "tools/release_gate.py",
        "--workdir",
        str(workdir),
        "--json_report",
        str(report_path),
    ]).returncode

    th_before = truth_hash(workdir, TruthContract.v1())
    th_after = truth_hash(workdir, TruthContract.v1())
    epoch_id = next_epoch_id(workdir)
    append_epoch(
        workdir,
        epoch_id=epoch_id,
        kind="release_gate",
        truth_hash_before=th_before,
        truth_hash_after=th_after,
        meta={"rc": int(rc), "report": "ops/release_gate_report.json"},
    )
    if int(rc) == 0:
        _write_ops_status(workdir, {
            "schema": "ops_status_v1",
            "last_ok_truth_hash": th_after,
            "last_ok_epoch_id": epoch_id,
            "freeze_reason": None,
        })
        return 0

    _write_ops_status(workdir, {
        "schema": "ops_status_v1",
        "last_ok_truth_hash": th_before,
        "last_ok_epoch_id": max(0, epoch_id - 1),
        "freeze_reason": "release_gate_failed",
        "last_error": f"release_gate rc={int(rc)}",
    })
    return 3


def recover(workdir: Path) -> int:
    """Rollback truth to last known OK snapshot (ops/status.json)."""
    _ensure_dirs(workdir)
    _ensure_policy(workdir)
    st_path = workdir / "ops" / "status.json"
    if not st_path.exists():
        return 2
    try:
        st = json.loads(st_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
        print(f"[AURION][OPS_WARN] recover_read_status_failed err={e!r}")
        return 2

    th = str(st.get("last_ok_truth_hash") or "").strip()
    if not th:
        return 2

    restore_truth_from_snapshot(workdir, snapshot_hash=th, contract=TruthContract.v1())
    epoch_id = next_epoch_id(workdir)
    after = truth_hash(workdir, TruthContract.v1())
    append_epoch(
        workdir,
        epoch_id=epoch_id,
        kind="recover",
        truth_hash_before=th,
        truth_hash_after=after,
        meta={"snapshot": th},
    )
    _write_ops_status(workdir, {
        "schema": "ops_status_v1",
        "last_ok_truth_hash": after,
        "last_ok_epoch_id": epoch_id,
        "freeze_reason": None,
        "last_action": "recover",
    })
    return 0


def _run_cmd(py: str, args: list[str]) -> int:
    return int(subprocess.run([py] + args).returncode)


def _tick_once(workdir: Path, *, py: str, seed: int) -> int:
    """Run one deterministic tick in-place (truth scope)."""
    # Initialize if needed.
    if not (workdir / "world.json").exists():
        rc = _run_cmd(py, ["tools/game_tick_runner.py", str(workdir), "--init", "--ticks", "1", "--seed", str(int(seed))])
        if rc != 0:
            return rc
    return _run_cmd(py, ["tools/game_tick_runner.py", str(workdir), "--ticks", "1"])


def _run_hard_invariants(workdir: Path, *, py: str) -> tuple[bool, Path]:
    # Central invariant runner (hard/soft, registry-backed).
    out = workdir / "ops" / "invariant_report.json"
    rc = _run_cmd(py, ["tools/invariant_runner.py", "--workdir", str(workdir), "--out", str(out)])
    return (rc == 0), out


def _enqueue_backlog_item(workdir: Path, *, kind: str, payload: Dict[str, Any]) -> Path:
    """Write a deterministic backlog item into workdir/backlog/items/"""
    items = workdir / "backlog" / "items"
    items.mkdir(parents=True, exist_ok=True)
    # Deterministic id: epoch_id + kind.
    eid = next_epoch_id(workdir)
    bid = f"BL_{eid:06d}_{kind}".replace(" ", "_")
    p = items / f"{bid}.json"
    rec = {
        "schema": "backlog_item_v1",
        "id": bid,
        "severity": "HARD",
        "scope": "truth",
        "trigger": kind,
        "acceptance_tests": ["tools/economy_invariants.py"],
        "auto_plan": "manual_review",
        "dependencies": [],
        "payload": payload,
    }
    p.write_text(json.dumps(rec, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def _process_patch_queue(workdir: Path, *, py: str, policy: OrganismPolicy) -> None:
    """Process patch specs in patch_queue/proposed/ using patch_runner_v1.

    v11: only ops/ui_cache patches are eligible for auto promotion.
    """
    proposed = workdir / "patch_queue" / "proposed"
    proposed.mkdir(parents=True, exist_ok=True)
    staged = workdir / "patch_queue" / "staged"
    staged.mkdir(parents=True, exist_ok=True)
    promoted = workdir / "patch_queue" / "promoted"
    promoted.mkdir(parents=True, exist_ok=True)
    rejected = workdir / "patch_queue" / "rejected"
    rejected.mkdir(parents=True, exist_ok=True)

    for spec in sorted(proposed.glob("*.json")):
        try:
            obj = json.loads(spec.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
            print(f"[AURION][OPS_WARN] invalid_patch_spec path={spec} err={e!r}")
            spec.rename(rejected / spec.name)
            continue

        kind = str(obj.get("patch_kind") or "")
        # ops/ui patches are safe scopes; truth patches require approval and stricter runner.
        if kind in {"ops", "ui"}:
            pass
        elif kind in {"schema", "balance", "feature"}:
            # truth-scoped patch: allowed only if policy permits; approval is enforced by runner v2.
            if not policy.can_auto_promote_kind(kind):
                spec.rename(staged / spec.name)
                continue
        else:
            spec.rename(rejected / spec.name)
            continue


        if not policy.can_auto_promote_kind(kind):
            # Policy forbids autopromote.
            spec.rename(staged / spec.name)
            continue

        runner = "tools/patch_runner_v1.py" if kind in {"ops","ui"} else "tools/patch_runner_v2.py"
        rc = _run_cmd(py, [runner, "--workdir", str(workdir), "--patch", str(spec)])
        if rc == 0:
            spec.rename(promoted / spec.name)
        else:
            spec.rename(rejected / spec.name)


def _backlog_cycle(workdir: Path, *, truth_hash_value: str) -> None:
    """Scan reports -> write backlog items -> propose safe patches (ops/ui)."""
    findings = scan_ops_reports(workdir)
    write_backlog_items(workdir, findings)
    # Safe autopatches for ops/ui only
    propose_for_all_auto_patch_items(workdir=workdir, truth_hash_value=truth_hash_value)

    # Update ops status queue lengths (best-effort)
    try:
        st_path = workdir / "ops" / "status.json"
        st = _read_json(st_path)
        st.setdefault("schema", "ops_status_v1")
        st.setdefault("queue", {})
        st["queue"]["backlog"] = len(list((workdir / "backlog" / "items").glob("*.json")))
        st["queue"]["patches"] = len(list((workdir / "patch_queue" / "proposed").glob("*.json")))
        _write_ops_status(workdir, st)
    except OSError as e:
        print(f"[AURION][OPS_WARN] backlog_status_update_failed err={e!r}")



def run_loop(workdir: Path, *, tick_every_s: float, seed: int, start_stack: bool=False, api_host: str='127.0.0.1', api_port: int=8098, with_webui: bool=True, ticker_interval_s: int=10, with_studio: bool=False, studio_host: str='127.0.0.1', studio_port: int=8080) -> int:
    """Main organism loop.

    Unifies:
      - tick (truth) via existing runner (deterministic)
      - hard invariants (truth)
      - epoch/proof (truth metadata)
      - snapshot for rollback (ops/truth_snapshots)
      - backlog + autopatch for safe scopes (ops/ui)
      - optional child service orchestration (ops-only)

    Truth is never modified by wall-clock values; wall-clock is ops scheduling only.
    """
    _ensure_dirs(workdir)
    py = sys.executable
    policy = _ensure_policy(workdir)

    stack = None
    if start_stack:
        ui_cfg = policy.ui_server()
        stack = _start_stack(
            workdir,
            api_host=str(api_host),
            api_port=int(api_port),
            with_webui=bool(with_webui),
            tick_interval_s=int(ticker_interval_s),
            with_studio=bool(with_studio),
            studio_host=str(studio_host),
            studio_port=int(studio_port),
            with_ui_server=bool(ui_cfg.get("enabled", False)),
            ui_host=str(ui_cfg.get("host", "127.0.0.1")),
            ui_port=int(ui_cfg.get("port", 8099)),
        )
        # Persist pids (ops-only).
        (workdir / "ops" / "services.json").write_text(
            canonical_dumps({"schema": "ops_services_v1", **{k: v for k, v in stack.items() if k != "procs"}}) + "\n",
            encoding="utf-8",
        )

    # Ensure workdir has at least a baseline truth.
    if not (workdir / "world.json").exists():
        _tick_once(workdir, py=py, seed=seed)
        snapshot_truth(workdir, contract=TruthContract.v1())

    try:
        while True:
            policy = _ensure_policy(workdir)
            st = _read_json(workdir / "ops" / "status.json")
            if st.get("freeze_reason"):
                # Frozen: keep ops updated, but don't mutate truth.
                (workdir / "ops" / "health.json").write_text(
                    json.dumps(
                        {
                            "schema": "ops_health_v1",
                            "frozen": True,
                            "freeze_reason": st.get("freeze_reason"),
                            "stack": _collect_stack_health(stack) if stack is not None else {},
                        },
                        indent=2,
                        sort_keys=True,
                        ensure_ascii=False,
                    )
                    + "\n",
                    encoding="utf-8",
                )
                time.sleep(max(0.1, float(tick_every_s)))
                continue

            th_before = truth_hash(workdir, TruthContract.v1())
            rc_tick = _tick_once(workdir, py=py, seed=seed) if policy.tick_enabled() else 0
            if rc_tick != 0:
                freeze(workdir, f"tick_failed rc={rc_tick}")
                _enqueue_backlog_item(workdir, kind="tick_failed", payload={"rc": int(rc_tick)})
                time.sleep(max(0.1, float(tick_every_s)))
                continue

            th_after = truth_hash(workdir, TruthContract.v1())
            epoch_id = next_epoch_id(workdir)
            append_epoch(
                workdir,
                epoch_id=epoch_id,
                kind="tick",
                truth_hash_before=th_before,
                truth_hash_after=th_after,
                meta={"tick": 1},
            )

            ok_inv, inv_path = _run_hard_invariants(workdir, py=py)
            if ok_inv:
                snapshot_truth(workdir, contract=TruthContract.v1(), truth_hash_value=th_after)
                _write_ops_status(
                    workdir,
                    {
                        "schema": "ops_status_v1",
                        "last_ok_truth_hash": th_after,
                        "last_ok_epoch_id": epoch_id,
                        "freeze_reason": None,
                        "last_invariants_report": str(inv_path.relative_to(workdir).as_posix()),
                        "queue": {
                            "patches": len(list((workdir / "patch_queue" / "proposed").glob("*.json"))),
                            "backlog": len(list((workdir / "backlog" / "items").glob("*.json"))),
                        },
                    },
                )
            else:
                _enqueue_backlog_item(
                    workdir,
                    kind="hard_invariant_failed",
                    payload={"report": str(inv_path.relative_to(workdir).as_posix())},
                )
                recover(workdir)
                freeze(workdir, "hard_invariant_failed")

            # Backlog + safe autopatch proposals (ops/ui)
            _backlog_cycle(workdir, truth_hash_value=truth_hash(workdir, TruthContract.v1()))

            # Patch queue (ops/ui always; truth patches approval-gated via policy)
            _process_patch_queue(workdir, py=py, policy=policy)

            # Supervisor: restart child services if they died (ops-only).
            if stack is not None:
                _maybe_restart_stack(workdir, stack, policy)

                if stack.get("crash_loop"):
                    # Crash loop detected; freeze and stop stack (ops-only).
                    try:
                        freeze(workdir, "service_crash_loop")
                    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                        print(f"[AURION][OPS_WARN] freeze_failed reason=service_crash_loop err={e!r}")
                    try:
                        _stop_stack(workdir, stack)
                    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                        print(f"[AURION][OPS_WARN] stop_stack_failed err={e!r}")

            # Update health for UI.
            (workdir / "ops" / "health.json").write_text(
                json.dumps(
                    {
                        "schema": "ops_health_v1",
                        "truth_hash": truth_hash(workdir, TruthContract.v1()),
                        "last_ok_truth_hash": _read_json(workdir / "ops" / "status.json").get("last_ok_truth_hash"),
                        "freeze_reason": _read_json(workdir / "ops" / "status.json").get("freeze_reason"),
                        "stack": _collect_stack_health(stack) if stack is not None else {},
                    },
                    indent=2,
                    sort_keys=True,
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )

            time.sleep(max(0.1, float(tick_every_s)))
    except KeyboardInterrupt:
        return 0
    finally:
        if stack is not None:
            _stop_stack(stack)



def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None, help="AURION_DATA_DIR / workdir path")
    ap.add_argument("--bootstrap", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--stack", action="store_true", help="Start API+ticker as child processes (one entrypoint)")
    ap.add_argument("--api-host", type=str, default="127.0.0.1")
    ap.add_argument("--api-port", type=int, default=8098)
    ap.add_argument("--no-webui", action="store_true", help="Do not serve Web UI from API")
    ap.add_argument("--ticker-interval", type=int, default=10, help="Seconds between ticks for ticker child service")
    ap.add_argument("--with-studio", action="store_true", help="Start Studio HTTP API as child process")
    ap.add_argument("--studio-host", type=str, default="127.0.0.1")
    ap.add_argument("--studio-port", type=int, default=8080)
    ap.add_argument("--tick-every", type=float, default=2.0, help="ops scheduling only (seconds)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--release-gate", dest="release_gate", action="store_true")
    ap.add_argument("--recover", action="store_true")
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--reason", default="")
    args = ap.parse_args(argv)

    workdir = Path(args.workdir or ".").resolve()
    _ensure_dirs(workdir)
    _ensure_policy(workdir)

    if args.bootstrap:
        bootstrap(workdir)
        return 0
    if args.verify:
        return verify(workdir)
    if args.run:
        return run_loop(workdir, tick_every_s=float(args.tick_every), seed=int(args.seed), start_stack=bool(args.stack), api_host=str(args.api_host), api_port=int(args.api_port), with_webui=(not bool(args.no_webui)), ticker_interval_s=int(args.ticker_interval), with_studio=bool(args.with_studio or (os.environ.get("AURION_ENABLE_STUDIO") or "").strip()=="1"), studio_host=str(args.studio_host), studio_port=int(args.studio_port))
    if args.release_gate:
        return release_gate(workdir)
    if args.recover:
        return recover(workdir)
    if args.freeze:
        freeze(workdir, args.reason)
        return 0

    ap.error("No mode specified (use --bootstrap/--verify/--run/--release-gate/--recover/--freeze).")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())