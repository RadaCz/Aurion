"""Build-time label honesty — village.js shows the backend's real duration.

Diagnosis (2026-07-08): builds felt "instant" because the taskmaster/inspector
labelled every quick/build action "Instant (no queue)" from the ROUTE alone,
ignoring the backend's real per-level duration (game_contract_v0.json curve
4t@L1 -> 23t@L20, finish_tick enforced). The build was never instant; the UI
lied. This locks the fix: the time label is driven by `duration_ticks`, and
"instant" is shown ONLY when the backend duration is genuinely <= 0.

Static source contract (aurion_web/ only).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _fn_body(src: str, header: str) -> str:
    """Return the source of the function whose signature contains `header`,
    balanced by braces from its first `{`."""
    i = src.index(header)
    start = src.index("{", i)
    depth = 0
    for j in range(start, len(src)):
        c = src[j]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return src[start : j + 1]
    raise AssertionError(f"unbalanced braces after {header!r}")


def test_build_time_decision_is_a_single_pure_function():
    src = _read("js/village.js")
    assert "function buildTimeText" in src, "label decision must be centralized in buildTimeText"


def test_instant_label_only_when_backend_duration_is_zero():
    src = _read("js/village.js")
    body = _fn_body(src, "function buildTimeText")
    # the decision reads the backend's real duration
    assert "duration_ticks" in body, "buildTimeText must read action.duration_ticks"
    # both outcomes present: real duration text AND the instant text
    assert 'taskmaster.duration' in body
    assert 'taskmaster.instantBuild' in body
    # "instant" is gated by a zero/negative-duration check, and the non-zero
    # branch renders the real duration: <=0 ... instant ... duration (ternary order)
    z = body.index("<=0")
    inst = body.index("taskmaster.instantBuild")
    dur = body.index("taskmaster.duration")
    assert z < inst < dur, "instant must be the <=0 branch; positive durations show real ticks"


def test_route_based_instant_claim_is_gone():
    src = _read("js/village.js")
    # the only place the instant string is produced is buildTimeText — the old
    # route-based branches (actionUsesQuickBuild && !hasActiveBuildQueue -> instant)
    # must no longer mint the label.
    assert src.count("taskmaster.instantBuild") == 1, (
        "instant label must be produced in exactly one place (buildTimeText)"
    )
    body = _fn_body(src, "function buildTimeText")
    assert "taskmaster.instantBuild" in body
    # decision must not depend on the route/queue heuristic
    assert "actionUsesQuickBuild" not in body
    assert "hasActiveBuildQueue" not in body


def test_helpers_and_keys_preserved():
    src = _read("js/village.js")
    en = _read("i18n/en.js")
    # symbols other modules / guards depend on stay present
    for sym in ("actionUsesQuickBuild", "hasActiveBuildQueue", "playerActionStackHtml"):
        assert sym in src, f"{sym} must remain (used by build_queue_dock / guards)"
    for key in ("taskmaster.buildTimeEstimate", "buildQueue.instantHint"):
        assert key in en


def test_build_time_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("taskmaster.duration", "taskmaster.instantBuild", "taskmaster.buildTimeEstimate"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
