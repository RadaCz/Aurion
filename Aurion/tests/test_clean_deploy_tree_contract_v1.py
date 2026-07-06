"""BLOK 6 gate: the clean deploy tree drops all cruft and keeps the essentials."""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.gate, pytest.mark.contract]


def test_clean_deploy_tree_is_clean_and_complete() -> None:
    from tools.clean_deploy_tree_contract_v1 import ROOT, audit

    d = audit(ROOT)
    assert d["essentials_missing"] == [], f"pruned essentials: {d['essentials_missing']}"
    assert d["offenders"] == [], f"cruft in clean set: {d['offenders']}"
    assert d["file_count"] > 100, "clean set is suspiciously small"
    assert d["ok"], d["verdict"]
