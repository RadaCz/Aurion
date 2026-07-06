import argparse
import json

from aurion.patches.patch_registry import compute_patch_health


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="aurion.patch_health")
    p.add_argument("--json", action="store_true", help="Emit full JSON")
    args = p.parse_args(argv)

    res = compute_patch_health()
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False, sort_keys=True))
    else:
        print(res.get("summary", ""))
        hs = res.get("metrics", {}).get("health_score")
        if hs is not None:
            print(f"health_score={hs:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
