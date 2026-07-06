import argparse, os, json
from pathlib import Path

def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="studio.patch_cli")
    p.add_argument("workdir")
    p.add_argument("--order-id", required=True)
    p.add_argument("--patch-name", required=True, help="e.g. v2_add_feature.json")
    p.add_argument("--write", action="append", default=[], help="relpath=content")
    args = p.parse_args(argv)

    out_dir = Path(args.workdir) / "patches" / args.order_id
    os.makedirs(out_dir, exist_ok=True)
    patch = {"write": {}}
    for item in args.write:
        if "=" not in item:
            continue
        k,v=item.split("=",1)
        patch["write"][k]=v
    (out_dir / args.patch_name).write_text(json.dumps(patch, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(str(out_dir / args.patch_name))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
