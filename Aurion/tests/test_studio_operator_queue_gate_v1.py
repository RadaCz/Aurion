"""Release-gate wrapper: the operator approval queue browser gate must pass
end-to-end (real auth server + Playwright, 3 viewports) AND explicitly emit
the A2.2 review verdict.

This makes tools/studio_operator_queue_gate_v1.py discoverable through the
test manifest and part of the Studio release suite (`pytest -k studio`),
alongside the agent-service gate wrapper. The standalone command stays:

    python -m tools.studio_operator_queue_gate_v1

Skip policy: ONLY a missing Playwright installation skips (explicit reason);
any runtime failure of the gate is a hard test failure, never a skip.
"""

from __future__ import annotations

import contextlib
import io

import pytest

pytestmark = [pytest.mark.api, pytest.mark.studio]


def test_studio_operator_queue_gate_passes():
    pytest.importorskip(
        "playwright.sync_api",
        reason="Playwright is not installed in this environment (browser gate needs it)",
    )
    from tools.studio_operator_queue_gate_v1 import main

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = main()
    out = buf.getvalue()
    print(out)  # surface the gate log on failure
    assert rc == 0
    # The gate must prove the A2.2 review flow specifically, not just the
    # earlier approval-queue behaviour.
    assert "STUDIO_OPERATOR_REVIEW_PASS" in out
