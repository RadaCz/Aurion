"""BLOK D gate: the enforced public UI surface has no hardcoded localhost."""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.gate, pytest.mark.ui]


def test_public_ui_has_no_hardcoded_localhost() -> None:
    from tools.public_ui_localhost_scan_v1 import run_scan

    doc = run_scan()
    assert doc["ok"], (
        f"{doc['verdict']} on {doc['enforced_roots']}:\n" + "\n".join(doc["offenders"])
    )
    assert doc["verdict"] == "PUBLIC_UI_NO_LOCALHOST_PASS"
