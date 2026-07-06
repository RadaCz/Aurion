"""BLOK C gate: the canonical Caddyfile strips /game and /studio, keeps /api."""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.gate, pytest.mark.contract]

REPO = Path(__file__).resolve().parents[1]


def test_reverse_proxy_prefix_contract_passes() -> None:
    from tools.reverse_proxy_prefix_contract_v1 import CADDYFILE, evaluate

    doc = evaluate(CADDYFILE.read_text(encoding="utf-8"))
    assert doc["ok"], f"{doc['verdict']}: failed={doc['failed_checks']}"
    assert doc["verdict"] == "REVERSE_PROXY_PREFIX_PASS"
