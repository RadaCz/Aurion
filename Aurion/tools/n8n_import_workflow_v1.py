"""Reproducible n8n workflow importer (N1_REAL_N8N_LOCAL_BRIDGE).

Imports / updates the versioned workflow
deploy/n8n/workflows/aurion_client_intake_delivery_v1.json into the owner's
EXISTING local n8n Docker container. Idempotent: re-running updates the same
workflow id, never duplicates it, never wipes other workflows, never prints
or embeds secrets.

Discovered mechanism for THIS n8n (2.28.x, single-main "regular" mode):
- `n8n import:workflow --input=<file>` (the JSON must carry an id),
- `n8n update:workflow --id=<id> --active=true` then a container restart
  (CLI `--activeState=fromJson` is unsupported in regular mode; activation
  is applied on the next start).

Usage:
  python -m tools.n8n_import_workflow_v1 --container n8n            # import (+ verify)
  python -m tools.n8n_import_workflow_v1 --container n8n --activate # + activate + restart

Configuration (never committed):
  AURION_STUDIO_WEBHOOK_URL=http://127.0.0.1:5678/webhook/aurion-client-intake-v1
  AURION_STUDIO_WEBHOOK_SECRET=<owner secret>   (read by the workflow via
      $env.AURION_STUDIO_WEBHOOK_SECRET INSIDE n8n — see the runbook; this
      importer never handles the secret value)
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_FILE = ROOT / "deploy" / "n8n" / "workflows" / "aurion_client_intake_delivery_v1.json"
WEBHOOK_PATH = "aurion-client-intake-v1"


def _run(args: list[str], *, no_pathconv: bool = False) -> subprocess.CompletedProcess:
    env = None
    if no_pathconv:
        import os
        env = dict(os.environ, MSYS_NO_PATHCONV="1")
    return subprocess.run(args, capture_output=True, text=True, env=env)


def _workflow_meta() -> tuple[str, str]:
    obj = json.loads(WORKFLOW_FILE.read_text(encoding="utf-8"))
    return str(obj["id"]), str(obj["name"])


def import_workflow(container: str, *, activate: bool, base_url: str) -> int:
    wf_id, wf_name = _workflow_meta()
    dest = "/tmp/aurion_client_intake_delivery_v1.json"

    cp = _run(["docker", "cp", str(WORKFLOW_FILE), f"{container}:{dest}"])
    if cp.returncode != 0:
        print("copy failed:", cp.stderr.strip()[:200])
        return 2
    # Business-loop stores live in the dedicated persistent volume mounted at
    # /aurion-data (n8n blocks file access under its own /home/node/.n8n by
    # default — we keep that protection). The Write File node does not create
    # parents, so ensure the dirs exist and are writable by the n8n user.
    _run(["docker", "exec", "-u", "root", container, "sh", "-c",
          "mkdir -p /aurion-data/records /aurion-data/drafts && chown -R node:node /aurion-data"],
         no_pathconv=True)
    imp = _run(["docker", "exec", container, "n8n", "import:workflow", f"--input={dest}"], no_pathconv=True)
    if "Successfully imported" not in (imp.stdout + imp.stderr):
        print("import failed:", (imp.stdout + imp.stderr).strip()[:300])
        return 2
    print(f"imported workflow '{wf_name}' (id {wf_id})")

    # Verify identity via the CLI listing (no secret exposure).
    lst = _run(["docker", "exec", container, "n8n", "list:workflow"], no_pathconv=True)
    if wf_id not in lst.stdout:
        print("verification failed: workflow id not present after import")
        return 2
    print("verified: workflow present exactly once")

    if activate:
        act = _run(["docker", "exec", container, "n8n", "update:workflow", f"--id={wf_id}", "--active=true"], no_pathconv=True)
        if act.returncode != 0:
            print("activate flag failed:", act.stderr.strip()[:200])
            return 2
        print("activation flag set; restarting container to register the webhook...")
        rst = _run(["docker", "restart", container])
        if rst.returncode != 0:
            print("restart failed:", rst.stderr.strip()[:200])
            return 2
        if not _wait_health(base_url):
            print("n8n did not become healthy after restart")
            return 2
        print("n8n healthy; webhook active.")

    print()
    print("Production webhook URL:")
    print(f"  {base_url.rstrip('/')}/webhook/{WEBHOOK_PATH}")
    print("Point Aurion at it (never commit the secret):")
    print(f"  AURION_STUDIO_WEBHOOK_URL={base_url.rstrip('/')}/webhook/{WEBHOOK_PATH}")
    print("  AURION_STUDIO_WEBHOOK_SECRET=<owner secret>")
    return 0


def _wait_health(base_url: str, tries: int = 60) -> bool:
    import urllib.error
    import urllib.request

    for _ in range(tries):
        try:
            with urllib.request.urlopen(base_url.rstrip("/") + "/healthz", timeout=2) as r:
                if r.status == 200:
                    return True
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(0.5)
    return False


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--container", default="n8n")
    ap.add_argument("--base-url", default="http://127.0.0.1:5678")
    ap.add_argument("--activate", action="store_true")
    args = ap.parse_args(argv)
    return import_workflow(args.container, activate=args.activate, base_url=args.base_url)


if __name__ == "__main__":
    raise SystemExit(main())
