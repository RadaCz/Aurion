from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _build_onboarding_payload() -> Dict[str, Any]:
    """Build a deterministic, minimal onboarding payload.

    The payload is intentionally small but semantically meaningful.
    It contains a few steps with ids, titles, and required fields.
    """

    steps: List[Dict[str, Any]] = [
        {
            "id": "welcome",
            "title": "Welcome",
            "copy": "Aurion is deterministic. Your actions become truth.",
            "fields": [],
        },
        {
            "id": "profile",
            "title": "Create profile",
            "copy": "Pick a visible name. Used in reports and alliances.",
            "fields": [
                {"key": "display_name", "type": "str", "min_len": 2, "max_len": 24},
            ],
        },
        {
            "id": "choose_realm",
            "title": "Choose realm",
            "copy": "Select a realm seed for your first village.",
            "fields": [
                {"key": "realm_seed", "type": "int", "min": 1, "max": 9999},
            ],
        },
        {
            "id": "spawn_village",
            "title": "Spawn village",
            "copy": "Claim your first tile and start the loop.",
            "fields": [
                {"key": "village_name", "type": "str", "min_len": 2, "max_len": 32},
            ],
        },
    ]

    return {
        "schema": "game_portal_onboarding_artifact_v1",
        "schema_version": 1,
        "steps": steps,
        "ui_hints": {"primary_cta": "Start", "secondary_cta": "Learn more"},
    }


def export_game_portal_onboarding(*, repo_root: Path, work_root: Path) -> Tuple[Path, Path]:
    """Export the portal onboarding payload and its evidence report.

    Writes:
      - game/out/artifacts/portal_onboarding.json (payload)
      - reports/game_portal_onboarding.json (report)

    The report is deterministic and suitable for scoreboard gating.
    """

    _ = repo_root  # reserved for future read-only inputs

    payload_dir = work_root / "game" / "out" / "artifacts"
    payload_dir.mkdir(parents=True, exist_ok=True)
    payload_path = payload_dir / "portal_onboarding.json"

    payload_obj = _build_onboarding_payload()
    payload_bytes = canonical_dumps(payload_obj).encode("utf-8")

    if not payload_path.exists():
        payload_path.write_bytes(payload_bytes)
    else:
        existing = payload_path.read_bytes()
        if existing != payload_bytes:
            raise ValueError("portal_onboarding payload differs from canonical output")

    payload_sha256 = _sha256_bytes(payload_path.read_bytes())

    report_obj: Dict[str, Any] = {
        "schema": "game_portal_onboarding_v1",
        "schema_version": 1,
        "ok": True,
        "payload_path": (Path("artifacts") / "portal_onboarding.json").as_posix(),
        "payload_sha256": str(payload_sha256),
        "steps_total": int(len(payload_obj.get("steps") or [])),
        "generated_by": "tools/game_portal_onboarding_export.py",
        "inputs_hash": "",
    }

    report_path = work_root / "reports" / "game_portal_onboarding.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(canonical_dumps(report_obj), encoding="utf-8")

    return payload_path, report_path


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Export deterministic game portal onboarding artifact + report")
    p.add_argument("--work-root", required=True)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_portal_onboarding(repo_root=repo_root, work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
