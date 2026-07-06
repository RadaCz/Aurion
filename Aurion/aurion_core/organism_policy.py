"""Organism policy (ops-level, not truth).

Policy controls what the orchestrator is allowed to auto-promote.
It must live in ops/ (or be injected at runtime) and must never be hashed
into truth.

Design goals:
  - tiny JSON schema
  - conservative defaults
  - deterministic evaluation

Note: ops policy is not part of truth determinism. It may use non-canonical
JSON formatting.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict


DEFAULT_POLICY_V1: Dict[str, Any] = {
    "schema": "organism_policy_v1",
    # Whether the orchestrator may run ticks automatically.
    "tick_enabled": True,
    # Patch auto-promotion allowlist.
    # Truth-scoped patches are disabled by default (require manual approval).
    "auto_promote_kinds": ["ops", "ui"],
    # Freeze threshold: number of consecutive hard failures before freezing.
    "freeze_after_hard_failures": 1,
    # Security.
    "require_command_sig": False,
    # Child service supervision.
    "max_service_restarts": 3,
    "crash_window_seconds": 60,
    "restart_backoff_seconds": [1, 2, 4, 8, 10],
    "freeze_on_crash_loop": True,
    # Optional standalone UI static server (ops-level).
    "ui_server": {"enabled": False, "host": "127.0.0.1", "port": 8099},
    # Ops-only rate limit for API.
    "rate_limit": {"enabled": False, "per_minute": 60},
    # Run-loop cadence (ops scheduling only; does not affect truth).
    "sleep_seconds": 2,
}


def normalize_policy(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Return a normalized policy dict with defaults and basic type checks."""
    out: Dict[str, Any] = dict(DEFAULT_POLICY_V1)
    # Only accept known keys.
    for k, v in raw.items():
        if k in out:
            out[k] = v
    out["schema"] = "organism_policy_v1"

    # Coerce/validate a few key types defensively.
    out["tick_enabled"] = bool(out.get("tick_enabled", True))

    allow = out.get("auto_promote_kinds")
    if not isinstance(allow, list):
        out["auto_promote_kinds"] = ["ops", "ui"]
    else:
        out["auto_promote_kinds"] = [str(x) for x in allow]

    try:
        out["freeze_after_hard_failures"] = max(1, int(out.get("freeze_after_hard_failures", 1)))
    except (TypeError, ValueError):
        out["freeze_after_hard_failures"] = 1

    out["require_command_sig"] = bool(out.get("require_command_sig", False))

    try:
        out["max_service_restarts"] = max(0, int(out.get("max_service_restarts", 3)))
    except (TypeError, ValueError):
        out["max_service_restarts"] = 3

    ui = out.get("ui_server")
    if not isinstance(ui, dict):
        ui = {"enabled": False, "host": "127.0.0.1", "port": 8099}
    ui_enabled = bool(ui.get("enabled", False))
    ui_host = str(ui.get("host", "127.0.0.1"))
    try:
        ui_port = int(ui.get("port", 8099))
    except (TypeError, ValueError):
        ui_port = 8099
    if ui_port <= 0:
        ui_port = 8099
    out["ui_server"] = {"enabled": ui_enabled, "host": ui_host, "port": ui_port}

    rl = out.get("rate_limit")
    if not isinstance(rl, dict):
        rl = {"enabled": False, "per_minute": 60}
    rl_enabled = bool(rl.get("enabled", False))
    try:
        rl_per = max(1, int(rl.get("per_minute", 60)))
    except (TypeError, ValueError):
        rl_per = 60
    out["rate_limit"] = {"enabled": rl_enabled, "per_minute": rl_per}

    try:
        out["sleep_seconds"] = max(0, int(out.get("sleep_seconds", 2)))
    except (TypeError, ValueError):
        out["sleep_seconds"] = 2

    return out


@dataclass(frozen=True)
class OrganismPolicy:
    raw: Dict[str, Any]

    @staticmethod
    def default() -> "OrganismPolicy":
        return OrganismPolicy(raw=dict(DEFAULT_POLICY_V1))

    @staticmethod
    def load(path: Path) -> "OrganismPolicy":
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return OrganismPolicy.default()
            if raw.get("schema") != "organism_policy_v1":
                return OrganismPolicy.default()
            return OrganismPolicy(raw=normalize_policy(raw))
        except (TypeError, ValueError):
            return OrganismPolicy.default()

    def save_if_missing(self, path: Path) -> None:
        p = Path(path)
        if p.exists():
            return
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.raw, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def tick_enabled(self) -> bool:
        return bool(self.raw.get("tick_enabled", True))

    def sleep_seconds(self) -> int:
        try:
            return max(0, int(self.raw.get("sleep_seconds", 2)))
        except (TypeError, ValueError):
            return 2

    def can_auto_promote_kind(self, kind: str) -> bool:
        allow = self.raw.get("auto_promote_kinds", [])
        if not isinstance(allow, list):
            return False
        return str(kind) in [str(x) for x in allow]

    def freeze_after_hard_failures(self) -> int:
        try:
            return max(1, int(self.raw.get("freeze_after_hard_failures", 1)))
        except (TypeError, ValueError):
            return 1

    def max_service_restarts(self) -> int:
        try:
            return max(0, int(self.raw.get("max_service_restarts", 3)))
        except (TypeError, ValueError):
            return 3

    def ui_server(self) -> Dict[str, Any]:
        ui = self.raw.get("ui_server")
        if not isinstance(ui, dict):
            return {"enabled": False, "host": "127.0.0.1", "port": 8099}
        return {
            "enabled": bool(ui.get("enabled", False)),
            "host": str(ui.get("host", "127.0.0.1")),
            "port": int(ui.get("port", 8099)),
        }

    