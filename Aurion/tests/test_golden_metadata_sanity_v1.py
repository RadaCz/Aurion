"""Golden baseline metadata sanity guard (2026-07-14 arch guard).

Golden files are the byte-identity truth for engine + content. A subtle
corruption (truncated hash, dropped subtree, non-hex character) would
silently pass byte-identical replays and only fail on regeneration —
which is exactly when goldens matter most.

This guard asserts each baseline_v*.json has:
- valid top-level shape (baseline_id, combined_hash, contract, state, ticks, seed)
- 64-char hex SHA-256 combined_hash + contract.hash
- v4+ also has meta.content_hash + meta.ruleset_hash

Doesn't rerun the ticks (that's the golden lane's job). Only structural
integrity. Catches "file got half-written" or "content_hash cleared to
empty string" corruptions.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DIR = ROOT / "game" / "golden"

HEX64 = re.compile(r"^[0-9a-f]{64}$")

REQUIRED_TOP_LEVEL = {"baseline_id", "combined_hash", "contract", "state", "ticks", "seed"}


def _baselines() -> list[tuple[Path, dict]]:
    out = []
    for p in sorted(GOLDEN_DIR.glob("baseline_*.json")):
        out.append((p, json.loads(p.read_text(encoding="utf-8"))))
    return out


def test_at_least_one_baseline_present_v1() -> None:
    baselines = _baselines()
    assert baselines, "no baseline_*.json in game/golden/ — golden lane cannot verify determinism"
    assert len(baselines) >= 1


def test_top_level_shape_v1() -> None:
    for path, doc in _baselines():
        missing = REQUIRED_TOP_LEVEL - set(doc.keys())
        assert not missing, f"{path.name} missing top-level keys: {sorted(missing)}"


def test_combined_hash_is_sha256_hex_v1() -> None:
    for path, doc in _baselines():
        h = doc.get("combined_hash")
        assert isinstance(h, str), f"{path.name}: combined_hash is not a string"
        assert HEX64.match(h), (
            f"{path.name}: combined_hash {h!r} is not a 64-char SHA-256 hex — corruption?"
        )


def test_contract_hash_is_sha256_hex_v1() -> None:
    for path, doc in _baselines():
        c = doc.get("contract") or {}
        assert isinstance(c, dict), f"{path.name}: contract is not a dict"
        assert "hash" in c and "path" in c, f"{path.name}: contract missing hash/path"
        h = c["hash"]
        assert isinstance(h, str) and HEX64.match(h), (
            f"{path.name}: contract.hash {h!r} is not 64-char SHA-256 hex"
        )


def test_v4_meta_present_v1() -> None:
    """Baseline v4 uses the newer meta block with content_hash + ruleset_hash.
    Older baselines (v1-v3) predate the block — allowed to miss it."""
    for path, doc in _baselines():
        if path.stem == "baseline_v4":
            meta = doc.get("meta") or {}
            for key in ("content_hash", "ruleset_hash", "engine_semver"):
                assert key in meta, f"{path.name}: meta.{key} missing"
            for hkey in ("content_hash", "ruleset_hash"):
                h = meta.get(hkey)
                assert isinstance(h, str) and HEX64.match(h), (
                    f"{path.name}: meta.{hkey} {h!r} is not 64-char SHA-256 hex"
                )
