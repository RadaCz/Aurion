import argparse
import json
import sys

from .bundle_verify import verify_bundle_zip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Verify an exported Studio bundle zip using embedded runtime proof.")
    ap.add_argument("zip_path", help="Path to exported bundle zip.")
    args = ap.parse_args(argv)

    ok, msg = verify_bundle_zip(args.zip_path)
    # PART B1: CLI is the ONLY place that adds "VERDICT:" prefix
    # msg from bundle_verify.py does NOT contain "VERDICT:" prefix
    if ok:
        verdict = "VERDICT: PASS"
    else:
        # Remove any accidental "VERDICT:" prefix from msg (defensive)
        clean_msg = msg.replace("VERDICT: ", "").replace("VERDICT:", "").strip()
        verdict = f"VERDICT: FAIL - {clean_msg}"
    out = {"status": "ok" if ok else "fail", "reason": msg, "verdict": verdict, "zip_path": args.zip_path}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    # Print verdict to stderr for CI/automation
    print(verdict, file=sys.stderr)
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
