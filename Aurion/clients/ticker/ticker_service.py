from __future__ import annotations

import argparse
import inspect
import json
import os
from pathlib import Path

from game.mvp.tick_runner import run_tick  # type: ignore


def _sanitize_commands_jsonl(workdir: str) -> None:
    """Best-effort hygiene for dev runs.

    If commands.jsonl contains entries older than the current world tick, the strict
    tick runner will abort with `command_in_past`. That is a good invariant for core,
    but in dev runs it's better to keep the ticker alive.

    This function removes stale commands (tick < world.tick) deterministically.
    """
    try:
        wd = Path(workdir)
        world_path = wd / "world.json"
        commands_path = wd / "commands.jsonl"
        if not world_path.exists() or not commands_path.exists():
            return
        world = json.loads(world_path.read_text(encoding="utf-8"))
        cur_tick = int(world.get("tick", 0) or 0)
        if cur_tick <= 0:
            return
        lines = commands_path.read_text(encoding="utf-8").splitlines()
        kept: list[str] = []
        dropped = 0
        for ln in lines:
            s = ln.strip()
            if not s:
                continue
            try:
                obj = json.loads(s)
                ct = int(obj.get("tick", 0) or 0)
                if ct >= cur_tick:
                    kept.append(s)
                else:
                    dropped += 1
            except (OSError, UnicodeDecodeError, ValueError, TypeError) as e:
                print("[OPS_WARN] ticker_service corrupted command line dropped", str(e))
                dropped += 1
        if dropped > 0:
            commands_path.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
    except (OSError, UnicodeDecodeError, ValueError, TypeError) as e:
        print("[OPS_WARN] ticker_service prune failed", str(e))
        return


def _default_contract_path() -> str | None:
    # Try a few common canonical locations
    candidates = [
        Path("game") / "game_contract_v0.json",
        Path("game") / "contract" / "game_contract_v0.json",
        Path("game") / "contracts" / "game_contract_v0.json",
        Path("docs") / "game_canon" / "game_contract_v0.json",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir", help="Game workdir (e.g. .\\examples\\game_workdir)")
    ap.add_argument("--every", type=int, default=None, help="Seconds between ticks (legacy flag)")
    ap.add_argument("--interval-seconds", type=int, default=None, help="Seconds between ticks (preferred)")
    ap.add_argument("--once", action="store_true", help="Run a single tick then exit (for VERIFY_GAME)")
    ap.add_argument("--contract", default=None, help="Optional contract path if required by run_tick()")
    ap.add_argument(
        "--strict",
        action="store_true",
        help=(
            "Strict mode: do not sanitize commands.jsonl (no silent drops/repairs). "
            "You can also enable via AURION_TICKER_STRICT=1."
        ),
    )
    args = ap.parse_args()

    env_strict = (os.environ.get("AURION_TICKER_STRICT") or "").strip().lower()
    strict = args.strict or env_strict in ("1", "true", "yes", "on")

    contract_path = args.contract or _default_contract_path()

    # Resolve interval from flags/env with a safe default.
    env_interval = os.environ.get("TICK_INTERVAL_SECONDS")
    interval = args.interval_seconds
    if interval is None:
        interval = args.every
    if interval is None:
        try:
            interval = int(env_interval) if env_interval else 10
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            interval = 10
    interval = max(1, int(interval))

    print(f"Game ticker running: every {interval}s. Ctrl+C to stop.")
    # Signature-aware call (run_tick(workdir) vs run_tick(workdir, contract_path))
    sig = inspect.signature(run_tick)
    params = list(sig.parameters.keys())
    needs_contract = len(params) >= 2

    def call_once():
        # Dev hygiene is allowed only in non-strict mode.
        # In strict mode we must fail loudly on corrupted/stale input.
        if not strict:
            _sanitize_commands_jsonl(args.workdir)
        if needs_contract:
            if not contract_path:
                raise SystemExit("Missing contract_path: pass --contract or add game_contract_v0.json")
            result = run_tick(args.workdir, contract_path)  # type: ignore
        else:
            result = run_tick(args.workdir)  # type: ignore
        
        # GAME PRODUCT AUTONOMY V1.2: Export product artifacts after each tick
        # GAME EXPORT HARDENING V1.2.1: No broad-except, audit logging
        try:
            from game.mvp.product_exports_v1 import export_game_product_artifacts_v1
            repo_root = str(Path(__file__).resolve().parents[2])  # <repo>/Aurion_v50
            export_result = export_game_product_artifacts_v1(repo_root=repo_root, workdir=args.workdir)
            if export_result.get("errors"):
                # Errors are already logged to audit, just print summary
                print(f"[GAME_EXPORT_WARN] Export errors: {export_result['errors']}")
        except (ImportError, OSError, ValueError, TypeError) as e:
            # Write to audit log (SSOT)
            audit_path = Path(args.workdir) / "ops" / "game_export_errors.jsonl"
            try:
                audit_path.parent.mkdir(parents=True, exist_ok=True)
                world = {}
                world_path = Path(args.workdir) / "world.json"
                if world_path.exists():
                    try:
                        import json
                        world = json.loads(world_path.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError, ValueError, TypeError):
                        pass
                tick = int(world.get("tick", 0) or 0) if isinstance(world, dict) else 0
                event = {
                    "code": "EXPORT_IMPORT_FAIL" if isinstance(e, ImportError) else "EXPORT_RUNTIME_FAIL",
                    "error": str(e),
                    "artifact": "all",
                    "tick": tick,
                }
                from aurion_core.canonical_json import canonical_dumps
                with open(audit_path, "a", encoding="utf-8", newline="\n") as f:
                    f.write(canonical_dumps(event) + "\n")
            except (OSError, UnicodeDecodeError, ValueError, TypeError):
                pass
            print(f"[GAME_EXPORT_ERROR] Failed to export artifacts: {e}")
        
        return result

    if args.once:
        call_once()
        return 0

    # naive loop (sleep handled inside run_tick or external scheduler; keep simple here)
    import time
    while True:
        call_once()
        time.sleep(max(1, interval))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
