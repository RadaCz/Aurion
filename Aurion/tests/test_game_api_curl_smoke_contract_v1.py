"""Regression gate for the local Game API smoke/curl contract."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools import game_api_curl_smoke_contract_v1 as smoke_contract

pytestmark = [pytest.mark.slow_io, pytest.mark.t1]


def test_game_api_curl_smoke_contract_v1(tmp_path: Path) -> None:
    """The smoke contract must prove health, beta start, map, tile, and export endpoints."""
    workdir = tmp_path / "work"
    report_path = tmp_path / "smoke_report.json"

    rc = smoke_contract.main(
        [
            "--workdir",
            str(workdir),
            "--report",
            str(report_path),
            "--reset-workdir",
        ]
    )

    assert rc == 0
    assert report_path.exists()
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report.get("schema") == "game_api_curl_smoke_contract_v1"
    assert report.get("ok") is True
    probe_names = [str(p.get("name") or "") for p in report.get("probes") or [] if isinstance(p, dict)]
    assert probe_names == [
        "health",
        "game_health",
        "beta_start",
        "profile",
        "map",
        "tile_explain",
        "export_latest",
    ]
    curl_plan = report.get("curl_plan") or []
    assert len(curl_plan) == 7
    assert any("/api/game/export?stage=MVP_READY&latest=1" in str(cmd) for cmd in curl_plan)
