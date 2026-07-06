"""Test that ticker service calls exporter (GAME PRODUCT AUTONOMY V1.2)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
pytestmark = [pytest.mark.t0]

from clients.ticker.ticker_service import main


@pytest.mark.smoke
def test_ticker_service_calls_exporter(tmp_path: Path, monkeypatch) -> None:
    """Test that ticker service calls exporter in --once mode."""
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    
    # Create minimal world.json
    world = {"tick": 0}
    (workdir / "world.json").write_text(json.dumps(world, sort_keys=True), encoding="utf-8")
    
    # Mock export function
    export_called = []
    
    def mock_export(*, repo_root: str, workdir: str) -> dict:
        export_called.append({"repo_root": repo_root, "workdir": workdir})
        return {"written": ["tick_snapshot.json"], "errors": []}
    
    # Mock run_tick to avoid actual game execution
    def mock_run_tick(workdir: str, *args, **kwargs):
        return {"tick": 1}
    
    with patch("clients.ticker.ticker_service.run_tick", side_effect=mock_run_tick):
        with patch("game.mvp.product_exports_v1.export_game_product_artifacts_v1", side_effect=mock_export):
                # Call ticker in --once mode (workdir is positional, not --workdir)
                import sys
                original_argv = sys.argv
                try:
                    sys.argv = ["ticker_service", "--once", str(workdir)]
                    main()
                except (SystemExit, KeyboardInterrupt):
                    pass
                finally:
                    sys.argv = original_argv
    
    # Verify exporter was called
    assert len(export_called) > 0, "Exporter should be called after run_tick"
    assert export_called[0]["workdir"] == str(workdir)
