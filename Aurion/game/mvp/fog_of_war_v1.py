"""Fog-of-war helpers — deterministic tile reveal sets."""

from __future__ import annotations


def initial_seen_tiles(cx: int, cy: int, radius: int) -> list[str]:
    """Deterministic initial fog-of-war reveal (square window)."""
    radius = max(0, int(radius))
    out: list[str] = []
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            out.append(f"{cx + dx},{cy + dy}")
    out.sort()
    return out
