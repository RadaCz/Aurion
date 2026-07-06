import argparse
import json
import time

from .backlog import process_backlog


def main(argv=None):
    ap = argparse.ArgumentParser(description="Aurion Studio production worker")
    ap.add_argument("workdir")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="Process backlog once and exit")
    mode.add_argument("--watch", action="store_true", help="Poll backlog in a loop")
    ap.add_argument("--limit", type=int, default=None, help="Max orders per sweep")
    ap.add_argument("--poll-interval", type=float, default=1.0, help="Sleep between sweeps in watch mode")
    ap.add_argument("--auto-payment", action="store_true", help="Simulate payment (testing / internal)")
    args = ap.parse_args(argv)

    def sweep():
        res = process_backlog(args.workdir, limit=args.limit, auto_payment=args.auto_payment)
        print(json.dumps({"status": "ok", "processed": len(res), "results": res}, indent=2))
        return len(res)

    if args.once:
        sweep()
        return 0

    # watch
    while True:
        sweep()
        # Sleep is an operational concern; it does not affect deterministic build artifacts.
        time.sleep(max(0.0, float(args.poll_interval)))


if __name__ == "__main__":
    raise SystemExit(main())
