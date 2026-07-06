
import argparse, json
from studio.e2e import run_e2e

def main():
    ap = argparse.ArgumentParser()
    # Keep positional workdir for tests, but also allow --workdir for ergonomics.
    ap.add_argument("workdir", nargs="?")
    ap.add_argument("--workdir", dest="workdir_flag", default=None)
    ap.add_argument("--order-id", default="demo_001")
    ap.add_argument("--run-dir", default=None)
    ap.add_argument("--auto-payment", action="store_true", help="Simulate payment to reach FULL_READY in one run")
    args = ap.parse_args()
    workdir = args.workdir_flag or args.workdir
    if not workdir:
        ap.error("the following arguments are required: workdir")
    res = run_e2e(workdir, order_id=args.order_id, run_dir=args.run_dir, auto_payment=args.auto_payment)
    print(json.dumps(res, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
