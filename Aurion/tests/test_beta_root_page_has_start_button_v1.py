from __future__ import annotations

from pathlib import Path


def test_beta_root_page_has_start_button_v1() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    html = (repo_root / 'clients' / 'game_api' / 'web_ui' / 'index.html').read_text(encoding='utf-8')
    assert 'START 60s PLAYTEST' in html
    assert 'RESET WORLD' in html
    assert 'EXPORT SEASON (DEV)' in html
