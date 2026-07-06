
import argparse, json
from studio.flow import run_flow

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir")
    ap.add_argument("order_id")
    ap.add_argument("--auto-payment", action="store_true")
    ap.add_argument("--run-dir", default=None)
    args = ap.parse_args()
    res = run_flow(args.workdir, args.order_id, auto_payment=args.auto_payment, run_dir=args.run_dir)
    print(json.dumps(res, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
