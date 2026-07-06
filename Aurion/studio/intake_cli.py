from __future__ import annotations

import argparse
import json
from pathlib import Path

from .catalog import normalize_options, template_ids
from .intake import create_order_from_template


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Create a NEW order JSON in a Studio workdir")
    p.add_argument("workdir", help="Studio workdir root")
    p.add_argument("--order-id", required=True, help="Order id to create (filename stem)")
    p.add_argument(
        "--template",
        required=True,
        choices=template_ids(),
        help="Template id (what the customer selected)",
    )
    p.add_argument(
        "--options-json",
        default="{}",
        help='Options JSON object (e.g. "{\\"title\\":\\"My Site\\"}")',
    )
    p.add_argument(
        "--options-file",
        default=None,
        help="Path to a JSON file containing options object. Alternative: pass --options-json @path",
    )
    # Backwards/ergonomic alias (people type --options naturally)
    p.add_argument(
        "--options",
        dest="options_json",
        help="Alias for --options-json",
    )
    args = p.parse_args(argv)

    # options source priority: --options-file > --options-json @file > --options-json inline
    opt_text = args.options_json
    if args.options_file:
        opt_text = Path(args.options_file).read_text(encoding="utf-8-sig")
    elif isinstance(opt_text, str) and opt_text.startswith("@"):  # allow: --options-json @options.json
        opt_text = Path(opt_text[1:]).read_text(encoding="utf-8-sig")

    try:
        opts_raw = json.loads(opt_text)
        if not isinstance(opts_raw, dict):
            raise ValueError("options_json_must_be_object")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:  # pragma: no cover
        msg = (
            f"invalid_options_json: {e}\n"
            "Hint (PowerShell): prefer --options-file .\\options.json (avoids quoting issues).\n"
            "Example:\n"
            "  @'{\"tool_name\":\"MyTool\",\"entrypoint\":\"mytool\"}'@ | Set-Content -Encoding utf8 .\\options.json\n"
            "  python -m studio.intake_cli WORKDIR --order-id t1 --template python_cli --options-file .\\options.json\n"
        )
        raise SystemExit(msg)

    try:
        opts = normalize_options(args.template, opts_raw)
    except ValueError as e:  # pragma: no cover
        raise SystemExit(str(e))

    path = create_order_from_template(
        args.workdir,
        args.order_id,
        args.template,
        options=opts,
        overwrite=True,
    )
    print(json.dumps({"status": "ok", "order_path": path, "order_id": args.order_id}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
