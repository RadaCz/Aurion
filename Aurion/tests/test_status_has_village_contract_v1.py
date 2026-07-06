from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / "game" / "mvp" / "status_cli.py").read_text(encoding="utf-8")


def test_status_exposes_has_village_contract():
    assert '"has_village": bool(village_id)' in SRC
    assert '"exists": bool(village_id)' in SRC
    assert '"missing_reason": "" if village_id else "no_village"' in SRC
