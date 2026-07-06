from __future__ import annotations

import argparse
import json

from .backlog import process_backlog


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Process all NEW orders in a workdir (backlog worker)")
    p.add_argument("workdir")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--auto-payment", action="store_true", help="Simulate payment to reach FULL_READY in one pass")
    args = p.parse_args(argv)

    res = process_backlog(args.workdir, limit=args.limit, auto_payment=args.auto_payment)
    print(json.dumps({"status": "ok", "processed": len(res), "results": res}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
