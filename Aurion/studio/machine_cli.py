
import argparse, json
from studio.machine import advance

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir")
    ap.add_argument("order_id")
    ap.add_argument("--auto-payment", action="store_true")
    args = ap.parse_args()
    meta = advance(args.workdir, args.order_id, auto_payment=args.auto_payment)
    print(json.dumps(meta, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
