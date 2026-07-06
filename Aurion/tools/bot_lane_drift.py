from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps


@dataclass(frozen=True)
class DriftResult:
    ok: bool
    changed: list[str]
    baseline: dict
    current: dict


def _load_json(path: Path) -> dict:
    import json

    return json.loads(path.read_text(encoding="utf-8"))


def compare_metrics(*, baseline_path: str, current: dict) -> DriftResult:
    bp = Path(baseline_path)
    if not bp.exists():
        raise FileNotFoundError(f"Missing baseline: {bp}")
    baseline = _load_json(bp)

    # Compare only common keys (ignore future schema extensions).
    keys = sorted(set(baseline.keys()).intersection(set(current.keys())))
    changed: list[str] = []
    for k in keys:
        if baseline.get(k) != current.get(k):
            changed.append(k)

    ok = (changed == [])
    return DriftResult(ok=ok, changed=changed, baseline=baseline, current=current)


def write_drift_report(path: str, r: DriftResult) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    out = {
        "schema": "bot_lane_drift_v1",
        "ok": bool(r.ok),
        "changed": list(r.changed),
        "baseline": dict(r.baseline),
        "current": dict(r.current),
    }
    p.write_text(canonical_dumps(out) + "\n", encoding="utf-8", newline="\n")


def write_drift_report_txt(path: str, r: DriftResult) -> None:
    """Human-readable drift report.

    Deterministic formatting:
    - stable key ordering (sorted)
    - stable newline convention
    """
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)

    lines: list[str] = []
    lines.append(f"drift_ok={str(bool(r.ok)).lower()}")
    if r.changed:
        lines.append("changed_keys:")
        for k in sorted(r.changed):
            b = r.baseline.get(k)
            c = r.current.get(k)
            lines.append(f"- {k}: baseline={b} current={c}")
    else:
        lines.append("changed_keys: (none)")

    p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
