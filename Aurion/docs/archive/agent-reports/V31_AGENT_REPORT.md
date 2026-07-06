# V31 Agent Report — Village / Map / Quest-Report Scene Polish

Verdict: `SCENE_POLISH_READY`.

Changes:

- Added `ui_scene_polish_v31.js`, a UI-only layer loaded after the v28 scene director.
- Added Village first scene guidance, Map first scene guidance, Quest reward path and Report reward path panels.
- Added static deterministic gate `tools/ui_scene_polish_gate_v1.py` with JSON/MD/HTML reports.
- Added run scripts and regression tests.
- Integrated `ui_scene_polish` into `tools/auto_closed_alpha_candidate_v1.py`.

Protected files:

- `clients/game_api/service.py`: unchanged.
- `game/mvp/tick_runner.py`: unchanged.

No Core, Studio, DAO, token/NFT, payment, tick, replay or proof behavior changed.
