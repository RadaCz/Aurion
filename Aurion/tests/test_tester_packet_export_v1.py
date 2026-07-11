from __future__ import annotations

import json
import zipfile
from pathlib import Path

from tools.alpha_feedback_validate_v1 import validate_feedback
from tools.tester_packet_export_v1 import build_feedback_template, export_tester_packet


def test_tester_packet_feedback_template_valid_v1() -> None:
    doc = build_feedback_template("friend_001")
    assert validate_feedback(doc) == []
    assert doc["schema"] == "alpha_feedback_v1"
    assert doc["tester"] == "friend_001"


def test_tester_packet_feedback_template_points_at_the_real_play_url_v1() -> None:
    # Regression: the "steps" example hardcoded a stale portal URL
    # (http://127.0.0.1:7070/, a "Play Now" button) that doesn't match the
    # real canonical player entry point (FRIEND_TESTER_GUIDE.md,
    # AURION.cmd, CLAUDE.md all agree on :8080/play.html). A tester
    # following this exact template would land on a dead port.
    doc = build_feedback_template("friend_001")
    steps_text = " ".join(doc["steps"])
    assert "127.0.0.1:8080" in steps_text or "play.html" in steps_text
    assert "7070" not in steps_text


def test_tester_packet_export_is_deterministic_v1(tmp_path: Path) -> None:
    r1 = export_tester_packet(out_dir=tmp_path / "out1", tester_id="friend_001", tick=10)
    r2 = export_tester_packet(out_dir=tmp_path / "out2", tester_id="friend_001", tick=10)

    assert r1.ok, r1.error
    assert r2.ok, r2.error
    assert r1.digest == r2.digest
    assert r1.files == r2.files

    b1 = Path(str(r1.packet_path)).read_bytes()
    b2 = Path(str(r2.packet_path)).read_bytes()
    assert b1 == b2


def test_tester_packet_zip_contract_v1(tmp_path: Path) -> None:
    res = export_tester_packet(out_dir=tmp_path / "out", tester_id="friend_002", tick=42)
    assert res.ok, res.error
    packet = Path(str(res.packet_path))
    assert packet.exists()

    with zipfile.ZipFile(packet, "r") as zf:
        names = sorted(zf.namelist())
        assert names == sorted(res.files)
        assert "README.md" in names
        assert "docs/FRIEND_TESTER_GUIDE.md" in names
        assert "docs/10_MIN_PLAYTEST.md" in names
        assert "feedback/feedback_template.json" in names
        assert "tester_packet_manifest.json" in names
        feedback = json.loads(zf.read("feedback/feedback_template.json").decode("utf-8"))
        manifest = json.loads(zf.read("tester_packet_manifest.json").decode("utf-8"))

    assert validate_feedback(feedback) == []
    assert feedback["tester"] == "friend_002"
    assert manifest["schema"] == "tester_packet_export_v1"
    assert manifest["tick"] == 42


def test_tester_packet_rejects_unsafe_tester_id_v1(tmp_path: Path) -> None:
    res = export_tester_packet(out_dir=tmp_path / "out", tester_id="../friend", tick=1)
    assert not res.ok
    assert res.error == "invalid_tester_id"


def test_tester_packet_rejects_negative_tick_v1(tmp_path: Path) -> None:
    res = export_tester_packet(out_dir=tmp_path / "out", tester_id="friend_001", tick=-1)
    assert not res.ok
    assert res.error == "tick_must_be_non_negative"
