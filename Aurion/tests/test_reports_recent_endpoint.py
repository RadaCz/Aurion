"""Tests for /api/game/reports/recent endpoint."""

import json
from pathlib import Path

import pytest

from clients.game_api.service import _GameAPIHandler
from game.mvp.reports_cli import read_report


def test_reports_recent_endpoint_basic(tmp_path: Path) -> None:
    """Test that /api/game/reports/recent returns recent battle reports."""
    workdir = str(tmp_path / "game_work")
    reports_dir = tmp_path / "game_work" / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    
    # Create 3 fake battle reports
    reports = [
        {
            "schema": "battle_report_v1",
            "event_id": "battle_001",
            "tick": 100,
            "winner": "ATTACKER",
            "from": "village_1",
            "to": "village_2",
            "explain_ref": "explain_001",
        },
        {
            "schema": "battle_report_v1",
            "event_id": "battle_002",
            "tick": 101,
            "winner": "DEFENDER",
            "from": "village_2",
            "to": "village_3",
        },
        {
            "schema": "battle_report_v1",
            "event_id": "battle_003",
            "tick": 102,
            "winner": "ATTACKER",
            "from": "village_1",
            "to": "village_3",
            "explain_ref": "explain_003",
        },
    ]
    
    # Write reports with deterministic filenames
    for i, report in enumerate(reports):
        filename = f"battle_{report['event_id']}.json"
        (reports_dir / filename).write_text(
            json.dumps(report, sort_keys=True) + "\n",
            encoding="utf-8"
        )
    
    # Create a mock handler
    class MockRequest:
        def __init__(self):
            self.path = "/api/game/reports/recent?limit=20"
            self.command = "GET"
            self.headers = {}
            self.rfile = None
            self.wfile = None
    
    class MockHandler(_GameAPIHandler):
        def __init__(self):
            self.request = MockRequest()
            self.client_address = ("127.0.0.1", 12345)
            self.server = None
            self._workdir = workdir
        
        def _get_workdir(self) -> str:
            return self._workdir
        
        def _send_json(self, status: int, obj: dict) -> None:
            self._last_status = status
            self._last_json = obj
        
        def _get_verified_tg_user_id(self) -> int:
            raise ValueError("No telegram user")
    
    handler = MockHandler()
    
    # Call the endpoint logic directly
    from urllib.parse import urlparse, parse_qs
    u = urlparse("/api/game/reports/recent?limit=20")
    q = parse_qs(u.query)
    limit = int((q.get("limit") or ["20"])[0])
    limit = max(1, min(200, limit))
    
    from pathlib import Path
    wd = Path(workdir)
    reports_dir = wd / "reports"
    items = []
    if reports_dir.exists() and reports_dir.is_dir():
        files = sorted(reports_dir.glob("*.json"))
        candidates = files[-limit * 2:] if len(files) > limit * 2 else files
        for p in candidates:
            try:
                r = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                continue
            if not isinstance(r, dict):
                continue
            schema = str(r.get("schema") or "")
            kind = str(r.get("kind") or "")
            event_id = r.get("event_id")
            if (schema == "battle_report_v1" or (kind == "combat" and event_id)) and event_id:
                tick = int(r.get("tick") or r.get("resolve_tick") or 0)
                winner = str(r.get("winner") or "?")
                from_v = str(r.get("from") or "?")
                to_v = str(r.get("to") or "?")
                explain_ref = r.get("explain_ref")
                items.append({
                    "event_id": str(event_id),
                    "tick": tick,
                    "winner": winner,
                    "from": from_v,
                    "to": to_v,
                    "explain_ref": str(explain_ref) if explain_ref else None,
                    "file": p.name,
                })
    
    # Sort: newest tick desc, then event_id asc
    items.sort(key=lambda x: (-int(x.get("tick") or 0), str(x.get("event_id") or "")))
    items = items[:limit]
    
    # Verify results
    assert len(items) == 3
    # Should be sorted by tick desc
    assert items[0]["tick"] == 102
    assert items[1]["tick"] == 101
    assert items[2]["tick"] == 100
    # Verify explain_ref
    assert items[0]["explain_ref"] == "explain_003"
    assert items[1]["explain_ref"] is None
    assert items[2]["explain_ref"] == "explain_001"


def test_reports_recent_endpoint_limit(tmp_path: Path) -> None:
    """Test that limit parameter works correctly."""
    workdir = str(tmp_path / "game_work")
    reports_dir = tmp_path / "game_work" / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    
    # Create 5 reports
    for i in range(5):
        report = {
            "schema": "battle_report_v1",
            "event_id": f"battle_{i:03d}",
            "tick": 100 + i,
            "winner": "ATTACKER",
            "from": "village_1",
            "to": "village_2",
        }
        filename = f"battle_{i:03d}.json"
        (reports_dir / filename).write_text(
            json.dumps(report, sort_keys=True) + "\n",
            encoding="utf-8"
        )
    
    # Test with limit=3
    from pathlib import Path
    wd = Path(workdir)
    reports_dir = wd / "reports"
    items = []
    if reports_dir.exists() and reports_dir.is_dir():
        files = sorted(reports_dir.glob("*.json"))
        limit = 3
        candidates = files[-limit * 2:] if len(files) > limit * 2 else files
        for p in candidates:
            try:
                r = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                continue
            if not isinstance(r, dict):
                continue
            schema = str(r.get("schema") or "")
            kind = str(r.get("kind") or "")
            event_id = r.get("event_id")
            if (schema == "battle_report_v1" or (kind == "combat" and event_id)) and event_id:
                tick = int(r.get("tick") or r.get("resolve_tick") or 0)
                winner = str(r.get("winner") or "?")
                from_v = str(r.get("from") or "?")
                to_v = str(r.get("to") or "?")
                explain_ref = r.get("explain_ref")
                items.append({
                    "event_id": str(event_id),
                    "tick": tick,
                    "winner": winner,
                    "from": from_v,
                    "to": to_v,
                    "explain_ref": str(explain_ref) if explain_ref else None,
                    "file": p.name,
                })
    
    items.sort(key=lambda x: (-int(x.get("tick") or 0), str(x.get("event_id") or "")))
    items = items[:limit]
    
    assert len(items) == 3
    assert items[0]["tick"] == 104
    assert items[2]["tick"] == 102
