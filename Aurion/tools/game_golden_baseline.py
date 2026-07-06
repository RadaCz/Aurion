"""Golden baseline generator for the deterministic MVP game loop.

Purpose
-------
Create a single, unambiguous proof artifact for the baseline world.

This script:
  1) Initializes a clean workdir via the canonical init (init_workdir).
  2) Runs N ticks with a fixed seed.
  3) Computes canonical hashes of core state files.
  4) Writes/updates the repo baseline file under game/golden/.

It is intentionally small and deterministic.

Example:
  python tools/game_golden_baseline.py --ticks 60 --seed 1
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple, Optional


# ensure repo root on sys.path (Windows-friendly when run as a script)
import sys


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from aurion_core.canonical_json import canonical_hash  # noqa: E402
from game.mvp.tick_runner import init_workdir, run  # noqa: E402


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _hash_file_json(path: Path) -> str:
    return canonical_hash(_read_json(path))


def _read_game_version(repo_root: Path) -> str:
    """
    Read GAME_VERSION from game/mvp/version.py without importing game (import side-effects not wanted here).
    """
    p = repo_root / "game" / "mvp" / "version.py"
    if not p.exists():
        return "UNKNOWN"
    txt = p.read_text(encoding="utf-8")
    for line in txt.splitlines():
        line_s = line.strip()
        if line_s.startswith("GAME_VERSION") and "=" in line_s:
            # GAME_VERSION = "1.0"
            rhs = line_s.split("=", 1)[1].strip()
            if rhs.startswith(("\"", "'")) and rhs.endswith(("\"", "'")) and len(rhs) >= 2:
                return rhs[1:-1]
    return "UNKNOWN"


def _hash_repo_json_tree(repo_root: Path, rel_dir: str) -> Tuple[str, List[Dict[str, str]]]:
    """
    Hash a repo directory of json/jsonl files deterministically.
    Returns (combined_hash, list_of_entries).
    """
    root = repo_root / rel_dir
    if not root.exists() or not root.is_dir():
        return "", []
    entries: List[Dict[str, str]] = []
    for p in sorted(root.rglob("*"), key=lambda _p: _p.relative_to(root).as_posix()):
        if p.is_dir():
            continue
        if p.suffix.lower() not in (".json", ".jsonl"):
            continue
        rel = p.relative_to(repo_root).as_posix()
        if p.suffix.lower() == ".json":
            h = _hash_file_json(p)
        else:
            lines = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
            h = canonical_hash(lines)
        entries.append({"path": rel, "hash": h})
    combined_hash = canonical_hash(entries)
    return combined_hash, entries


def _hash_optional_tree(root: Path) -> Tuple[str, List[Dict[str, str]]]:
    """Hash a directory of json/jsonl files deterministically.

    Returns (combined_hash, list_of_entries).
    """
    if not root.exists() or not root.is_dir():
        return "", []

    entries: List[Dict[str, str]] = []
    for p in sorted(root.rglob("*"), key=lambda _p: _p.relative_to(root).as_posix()):
        if p.is_dir():
            continue
        if p.suffix.lower() not in (".json", ".jsonl"):
            continue
        rel = p.relative_to(root).as_posix()
        if p.suffix.lower() == ".json":
            h = _hash_file_json(p)
        else:
            # jsonl: hash canonical JSON of list of parsed lines
            lines = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
            h = canonical_hash(lines)
        entries.append({"path": rel, "hash": h})

    combined_hash = canonical_hash(entries)
    return combined_hash, entries


def generate_baseline(workdir: str, seed: int, ticks: int, baseline_id: Optional[str] = None) -> Dict[str, Any]:
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)

    repo_root = Path(__file__).resolve().parents[1]

    # Hard reset the workdir for a clean proof.
    for child in sorted(wd.iterdir(), key=lambda p: p.as_posix()):
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink(missing_ok=True)

    init_workdir(str(wd), seed=seed)

    contract_path = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"
    contract_obj = _read_json(contract_path)
    contract_hash = canonical_hash(contract_obj)

    engine_semver = _read_game_version(repo_root)

    # Run ticks (deterministic). ticks may be 0.
    run(str(wd), contract_path=str(contract_path), ticks=int(ticks))

    world_obj = _read_json(wd / "world.json")
    ruleset_snapshot = {
        "params": world_obj.get("params", {}),
        "season": world_obj.get("season", {}),
    }
    ruleset_hash = canonical_hash(ruleset_snapshot)

    content_hash, content_entries = _hash_repo_json_tree(repo_root, "game/content")
    config_hash, config_entries = _hash_repo_json_tree(repo_root, "game/config")
    content_bundle = {
        "game/content": {"combined_hash": content_hash, "files": content_entries},
        "game/config": {"combined_hash": config_hash, "files": config_entries},
    }
    content_hash_all = canonical_hash(content_bundle)

    world_h = _hash_file_json(wd / "world.json")
    players_h = _hash_file_json(wd / "players.json")
    villages_h = _hash_file_json(wd / "villages.json")

    reports_hash, reports_entries = _hash_optional_tree(wd / "reports")
    replays_hash, replays_entries = _hash_optional_tree(wd / "replays")

    combined = canonical_hash(
        {
            "world.json": world_h,
            "players.json": players_h,
            "villages.json": villages_h,
            "reports": reports_hash,
            "replays": replays_hash,
        }
    )

    out: Dict[str, Any] = {
        "baseline_id": str(baseline_id or "baseline_v4"),
        "seed": int(seed),
        "ticks": int(ticks),
        "meta": {
            "engine_semver": str(engine_semver),
            "ruleset_hash": str(ruleset_hash),
            "content_hash": str(content_hash_all),
            "ruleset_snapshot": ruleset_snapshot,
            "content_snapshot": content_bundle,
        },
        "contract": {
            "path": "game/contracts/game_contract_v0.json",
            "hash": contract_hash,
        },
        "state": {
            "world.json": world_h,
            "players.json": players_h,
            "villages.json": villages_h,
        },
        "optional": {
            "reports": {"combined_hash": reports_hash, "files": reports_entries},
            "replays": {"combined_hash": replays_hash, "files": replays_entries},
        },
        "combined_hash": combined,
    }
    return out


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.game_golden_baseline")
    ap.add_argument(
        "--profile",
        type=str,
        default=None,
        help="Named baseline profile (e.g. baseline_v4). Overrides seed/ticks unless explicitly passed.",
    )
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--ticks", type=int, default=60)
    ap.add_argument(
        "--workdir",
        default=None,
        help="Optional workdir. If omitted, a temporary directory is used.",
    )
    ap.add_argument(
        "--check",
        action="store_true",
        help="Compare generated baseline against game/golden/baseline_v4.json and exit non-zero on mismatch.",
    )
    ap.add_argument(
        "--write",
        action="store_true",
        help="Write game/golden/baseline_v4.json in the repo (default: print JSON only).",
    )
    args = ap.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]

    profiles = {
        "baseline_v4": {"baseline_id": "baseline_v4", "seed": 1, "ticks": 60, "path": repo_root / "game" / "golden" / "baseline_v4.json"},
    }

    if args.profile:
        if args.profile not in profiles:
            print(f"ERROR: unknown profile: {args.profile}")
            return 2
        prof = profiles[args.profile]
        baseline_id = str(prof["baseline_id"])
        seed = int(args.seed) if "--seed" in (argv or []) else int(prof["seed"])
        ticks = int(args.ticks) if "--ticks" in (argv or []) else int(prof["ticks"])
        baseline_path = Path(prof["path"])
    else:
        baseline_id = "baseline_v4"
        seed = int(args.seed)
        ticks = int(args.ticks)
        baseline_path = repo_root / "game" / "golden" / "baseline_v4.json"

    if args.workdir:
        wd = Path(args.workdir)
        wd.mkdir(parents=True, exist_ok=True)
        baseline = generate_baseline(str(wd), seed=seed, ticks=ticks, baseline_id=baseline_id)
    else:
        with tempfile.TemporaryDirectory(prefix="aurion_golden_") as td:
            baseline = generate_baseline(td, seed=seed, ticks=ticks, baseline_id=baseline_id)

    if args.check:
        if not baseline_path.exists():
            print(f"ERROR: baseline file missing: {baseline_path}")
            return 2
        expected = json.loads(baseline_path.read_text(encoding="utf-8"))
        if baseline.get("combined_hash") != expected.get("combined_hash"):
            got_meta = baseline.get("meta", {}) if isinstance(baseline.get("meta"), dict) else {}
            exp_meta = expected.get("meta", {}) if isinstance(expected.get("meta"), dict) else {}
            got_ch = got_meta.get("content_hash")
            exp_ch = exp_meta.get("content_hash")
            if got_ch and exp_ch and str(got_ch) != str(exp_ch):
                print("GOLDEN BASELINE MISMATCH (CONTENT DRIFT)")
            else:
                print("GOLDEN BASELINE MISMATCH")
            print(json.dumps({
                "expected": expected.get("combined_hash"),
                "got": baseline.get("combined_hash"),
                "expected_content_hash": exp_ch,
                "got_content_hash": got_ch,
            }, indent=2, sort_keys=True, ensure_ascii=False))
            return 1
        # spot-check contract + core state hashes too
        for k in ("contract", "state"):
            if baseline.get(k) != expected.get(k):
                print(f"GOLDEN BASELINE MISMATCH in section: {k}")
                print(json.dumps({"expected": expected.get(k), "got": baseline.get(k)}, indent=2, sort_keys=True, ensure_ascii=False))
                return 1
        print("GOLDEN BASELINE OK")
        return 0

    if args.write:
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        with baseline_path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(baseline, indent=2, sort_keys=True, ensure_ascii=False))
        print(f"Wrote {baseline_path}")
        return 0

    print(json.dumps(baseline, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
