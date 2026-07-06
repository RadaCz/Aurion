from __future__ import annotations

import argparse
import json

from studio.api import export_run_bundle, latest_run, list_orders, list_runs
from studio.deliverables import list_deliverables


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m studio.api_cli")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("orders", help="List orders")
    p.add_argument("workdir")

    p = sub.add_parser("runs", help="List runs for an order")
    p.add_argument("workdir")
    p.add_argument("order_id")

    p = sub.add_parser("latest", help="Get latest run for an order")
    p.add_argument("workdir")
    p.add_argument("order_id")
    p.add_argument("--stage", default=None)

    p = sub.add_parser("deliverables", help="List deliverables")
    p.add_argument("workdir")

    p = sub.add_parser("export", help="Export a run bundle to a zip")
    p.add_argument("workdir")
    p.add_argument("order_id")
    p.add_argument("out_zip")
    p.add_argument(
        "--stage",
        default=None,
        help="Stage to export (e.g. FULL_READY). If omitted uses latest across stages.",
    )
    p.add_argument("--run-id", default=None, help="Explicit run_id (requires --stage).")
    p.add_argument(
        "--latest", action="store_true", help="Export latest run (optionally filtered by --stage)."
    )

    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)

    if args.cmd == "orders":
        print(json.dumps(list_orders(args.workdir), indent=2))
        return 0

    if args.cmd == "runs":
        print(json.dumps(list_runs(args.workdir, args.order_id), indent=2))
        return 0

    if args.cmd == "latest":
        print(json.dumps(latest_run(args.workdir, args.order_id, stage=args.stage), indent=2))
        return 0

    if args.cmd == "deliverables":
        print(json.dumps(list_deliverables(args.workdir), indent=2))
        return 0

    if args.cmd == "export":
        if args.run_id and args.latest:
            raise SystemExit("Choose either --run-id or --latest, not both.")

        if args.run_id:
            if args.stage is None:
                raise SystemExit("--stage is required when using --run-id")
            stage = args.stage
            run_id = args.run_id
        else:
            r = latest_run(args.workdir, args.order_id, stage=args.stage)
            if r is None:
                raise SystemExit("No runs found to export.")
            stage = r["stage"]
            run_id = r["run_id"]

        h = export_run_bundle(args.workdir, args.order_id, stage, run_id, args.out_zip)
        print(
            json.dumps(
                {
                    "order_id": args.order_id,
                    "stage": stage,
                    "run_id": run_id,
                    "zip": args.out_zip,
                    "sha256": h,
                },
                indent=2,
            )
        )
        return 0

    raise SystemExit(f"Unknown cmd: {args.cmd}")


if __name__ == "__main__":
    raise SystemExit(main())
