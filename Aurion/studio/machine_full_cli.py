
import argparse, json
from studio.machine import advance_to_full

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir")
    ap.add_argument("order_id")
    ap.add_argument("--no-auto-payment", action="store_true")
    args = ap.parse_args()
    meta = advance_to_full(args.workdir, args.order_id, auto_payment=(not args.no_auto_payment))
    print(json.dumps(meta, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
