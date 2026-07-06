"""Vertical Slice 1.0 helpers for contract/e2e tests."""

from __future__ import annotations

from tools.enable_vertical_slice_v1 import unhide_vs_surfaces


def ensure_vs1_contract_surfaces(workdir: str, *surfaces: str) -> None:
    """Unhide VS1-gated API surfaces after beta/start in depth contract tests.

    VS1 enables ui_hide for mafia/dao/research at beta/start. Contract tests that
    verify engine wiring must call this after bootstrap so GET/POST endpoints
    return 200 instead of disabled_by_vertical_slice 403.
    """
    if not surfaces:
        return
    unhide_vs_surfaces(workdir, *surfaces)
