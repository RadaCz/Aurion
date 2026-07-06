"""Backward-compat alias for the former dungeon engine.

This project renamed "Dungeon" -> "Expedition". Keep this module so older
clients/tests/imports don't break.
"""

from __future__ import annotations

from .expedition_engine import SCENES, select_scene, start_run, resolve_run

__all__ = [
    "SCENES",
    "select_scene",
    "start_run",
    "resolve_run",
]
