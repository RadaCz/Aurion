"""Deterministic command submitter (Phase 3.2).

Appends a single command JSON object into <workdir>/commands.jsonl.

Determinism rules
  - No wall-clock usage.
  - No randomness / uuid.
  - command_id is sha256(canonical_json(command)).hexdigest()[:16]

Exit codes
  0 OK
  2 bad inputs
  3 write failure
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps


@dataclass(frozen=True)
class SubmitResult:
    command_id: str
    line: str


def submit_command(*, workdir: str | Path, command: Dict[str, Any]) -> SubmitResult:
    """Append command to commands.jsonl in a deterministic format."""
    wd = Path(workdir)
    if not wd.exists():
        raise ValueError(f"workdir does not exist: {wd}")

    if not isinstance(command, dict) or not command:
        raise ValueError("command must be a non-empty dict")

    # Canonicalize before hashing to avoid dict-order dependence.
    canon = canonical_dumps(command)
    cid = sha256(canon.encode("utf-8")).hexdigest()[:16]

    # Embed deterministic id if not provided.
    cmd_obj = dict(command)
    cmd_obj.setdefault("id", cid)

    line = canonical_dumps(cmd_obj) + "\n"
    p = wd / "commands.jsonl"
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8", newline="\n") as f:
            f.write(line)
    except OSError as e:
        raise OSError(f"failed to append to {p}: {e}")

    return SubmitResult(command_id=str(cmd_obj["id"]), line=line)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--json", required=True, help="command JSON object")
    args = ap.parse_args()

    try:
        cmd = json.loads(str(args.json))
        res = submit_command(workdir=Path(args.workdir), command=cmd)
    except (ValueError, TypeError, json.JSONDecodeError) as e:
        print(f"FAIL: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"FAIL: {e}", file=sys.stderr)
        return 3

    print(res.command_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
