from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps


@dataclass(frozen=True)
class BotLaneMetrics:
    """Deterministic, low-entropy run metrics.

    This is intentionally simple: counts + a few SSOT fields.
    It exists to detect *behavioral drift* (pacing, output volume, error spam)
    even when tests remain green.
    """

    ok: bool
    seed: int
    ticks: int
    problems_count: int

    # Output volume signals.
    events_lines: int
    ledger_lines: int
    commands_lines: int
    activity_events_lines: int
    epoch_log_lines: int
    reports_files: int

    # Ops health signals.
    guardian_errors_lines: int


def _count_lines(p: Path) -> int:
    if not p.exists():
        return 0
    # Deterministic across platforms.
    txt = p.read_text(encoding="utf-8")
    if txt == "":
        return 0
    return len(txt.splitlines())


def _count_files(root: Path, *, suffix: str) -> int:
    if not root.exists():
        return 0
    # Determinism mines scan requires explicit sorting for filesystem walks.
    files = [p for p in sorted(root.rglob(f"*{suffix}"), key=lambda x: str(x.as_posix())) if p.is_file()]
    return int(len(files))


def collect_metrics(workdir: str) -> BotLaneMetrics:
    wd = Path(workdir)
    rep = wd / "reports" / "long_run_sim.json"
    if not rep.exists():
        raise FileNotFoundError(f"Missing long_run_sim report: {rep}")

    # Report is canonical JSON produced by tools.long_run_sim.
    import json

    data = json.loads(rep.read_text(encoding="utf-8"))
    ok = bool(data.get("ok"))
    seed = int(data.get("seed"))
    ticks = int(data.get("ticks"))
    problems = data.get("problems")
    problems_count = int(len(problems)) if isinstance(problems, list) else 0

    m = BotLaneMetrics(
        ok=ok,
        seed=seed,
        ticks=ticks,
        problems_count=problems_count,
        events_lines=_count_lines(wd / "events.jsonl"),
        ledger_lines=_count_lines(wd / "ledger.jsonl"),
        commands_lines=_count_lines(wd / "commands.jsonl"),
        activity_events_lines=_count_lines(wd / "activity_events.jsonl"),
        epoch_log_lines=_count_lines(wd / "epoch_log.jsonl"),
        reports_files=_count_files(wd / "reports", suffix=".json"),
        guardian_errors_lines=_count_lines(wd / "ops" / "guardian_errors.jsonl"),
    )
    return m


def metrics_to_dict(m: BotLaneMetrics) -> dict:
    return {
        "schema": "bot_lane_metrics_v1",
        "ok": bool(m.ok),
        "seed": int(m.seed),
        "ticks": int(m.ticks),
        "problems_count": int(m.problems_count),
        "events_lines": int(m.events_lines),
        "ledger_lines": int(m.ledger_lines),
        "commands_lines": int(m.commands_lines),
        "activity_events_lines": int(m.activity_events_lines),
        "epoch_log_lines": int(m.epoch_log_lines),
        "reports_files": int(m.reports_files),
        "guardian_errors_lines": int(m.guardian_errors_lines),
    }


def write_metrics_json(path: str, m: BotLaneMetrics) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(canonical_dumps(metrics_to_dict(m)) + "\n", encoding="utf-8", newline="\n")
