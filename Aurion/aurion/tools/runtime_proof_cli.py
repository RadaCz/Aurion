
import argparse
import json
import os
import sys
from typing import Any, Dict
from aurion.tools.proof import create_proof, verify_proof

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--contract", required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--verdict", required=False)
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--tests-summary", default=None, help="JSON string with tests summary (optional)")
    ap.add_argument("--key-file", action="append", default=None, help="Relative path under workdir to hash (repeatable)")
    args = ap.parse_args()

    if args.verify:
        ok, err = verify_proof(os.path.join(args.run_dir, "proof.json"), args.contract, args.workdir)
        if ok:
            print("OK")
            return 0
        print(f"FAIL: {err}", file=sys.stderr)
        return 3

    verdict = args.verdict
    if verdict is None:
        print("FAIL: --verdict is required unless --verify", file=sys.stderr)
        return 2

    tests: Dict[str, Any] = {"passed": None, "failed": None, "total": None, "returncode": None}
    if args.tests_summary:
        try:
            loaded = json.loads(args.tests_summary)
        except (json.JSONDecodeError, TypeError, ValueError) as e:
            # tests_summary is optional; if malformed we keep defaults but we do not silently swallow.
            print(f"WARN: invalid --tests-summary JSON: {e}", file=sys.stderr)
            loaded = None
        if isinstance(loaded, dict):
            tests = loaded

    proof_path = create_proof(args.run_dir, args.contract, args.workdir, verdict, tests, key_files=args.key_file)
    print(proof_path)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
