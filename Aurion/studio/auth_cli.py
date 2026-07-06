"""CLI helper to create deterministic auth users.

Supports two calling styles (to avoid Windows/PowerShell confusion):

Legacy positional:
  python -m studio.auth_cli <base_workdir> <user_id> <password> [--role user] [--role admin]

Flag style:
  python -m studio.auth_cli <base_workdir> create-user --user-id <id> --password <pw> [--role user]
"""

import argparse
import sys

from studio.auth import create_user


def main():
    argv = list(sys.argv[1:])

    # Allow: <workdir> create-user --user-id X --password Y ...
    if len(argv) >= 2 and argv[1] == "create-user":
        # Drop the subcommand token and parse a flag-style form.
        workdir = argv[0]
        rest = argv[2:]
        ap = argparse.ArgumentParser()
        ap.add_argument("--user-id", required=True)
        ap.add_argument("--password", required=True)
        ap.add_argument("--role", action="append", default=[])
        ap.add_argument("--disabled", action="store_true")
        ns = ap.parse_args(rest)
        args = argparse.Namespace(
            workdir=workdir,
            user_id=ns.user_id,
            password=ns.password,
            role=ns.role,
            disabled=ns.disabled,
        )
    else:
        # Legacy positional form.
        ap = argparse.ArgumentParser()
        ap.add_argument("workdir", help="Base workdir (will contain _auth/users.json)")
        ap.add_argument("user_id")
        ap.add_argument("password")
        ap.add_argument("--role", action="append", default=[])
        ap.add_argument("--disabled", action="store_true")
        args = ap.parse_args(argv)
    roles = args.role or ["user"]
    rec = create_user(args.workdir, args.user_id, args.password, roles=roles, disabled=bool(args.disabled))
    # Print minimal info (token is deterministic; caller can store it).
    print("USER:", rec["user_id"])
    print("ROLES:", ",".join(rec.get("roles") or []))
    print("TOKEN:", rec["token"])


if __name__ == "__main__":
    main()
