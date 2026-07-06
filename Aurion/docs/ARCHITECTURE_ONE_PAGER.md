# Architecture One-Pager

**When you change a feature, walk this path (in order):**

```
command registry (commands.py)
    → tick_runner.apply_command / helpers
        → workdir truth files
            → status_cli / player_flow / *_surface_v1 (read models)
                → service.py or *_route.py (HTTP)
                    → aurion_web/play.html (primary UI)
                        → tools/*_gate_v1.py (verification)
```

## Layer boundaries

| Layer | Location | Writes truth? |
|-------|----------|---------------|
| Command law | `game/mvp/commands.py` | Defines allowed types |
| Truth engine | `game/mvp/tick_runner.py` | Yes |
| Projections | `game/mvp/*_v1.py`, `status_cli.py` | No |
| HTTP | `clients/game_api/service.py`, `*_route.py` | No (enqueues commands) |
| Player UI | `aurion_web/play.html` | No |
| Legacy UI twins | `clients/game_api/web_ui`, `telegram_mini_app/static` | No — sync or allowlist ([test_ui_twin_modules_v1.py](../tests/test_ui_twin_modules_v1.py)) |

## Protected monoliths

- **`tick_runner.py`** (~13k lines): change only with golden baseline plan; command registry must stay aligned ([test_command_registry_aligned_v1.py](../tests/test_command_registry_aligned_v1.py)).
- **`service.py`** (~13k lines): extract routes (`quick_actions_route.py`, `season_route.py`, `village_route.py`, `dao_route.py`, `reports_route.py`, `ops_route.py`, `market_*_route.py`); no large inline edits ([SERVICE_PY_RULES.md](SERVICE_PY_RULES.md)).

## `.cmd` files

Root has many historical launchers. **Use:** `AURION/AURION.cmd verify` and `AURION/AURION_START.cmd` for daily work. Others are legacy entrypoints — see [REPO_HYGIENE.md](REPO_HYGIENE.md).

## Player experience sprints (v667+)

See [PLAYER_EXPERIENCE_ROADMAP_V667.md](../reports/PLAYER_EXPERIENCE_ROADMAP_V667.md). Primary surface is always `play.html` + read-only `*_surface_v1` modules.

**Sprint G gates (validation):** `retention_hook_gate_v1`, `social_surface_gate_v1`, `content_arc_autoplayer_v1`, `manual_playtest_packet_v1`.
