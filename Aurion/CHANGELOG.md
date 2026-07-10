# CHANGELOG

> **v671+ is chronicled in git history and [AURION_STATUS.md](AURION_STATUS.md), not here.** Current version: [VERSION.txt](VERSION.txt). Highlights since this log froze: v706 EN copy SSOT, v708 VS1 combat-first + Travian parity surfaces, 2026-07-07..10 clarity/coherence wave (combat depth, scout as unit, threat/defense, i18n localization, active orders). See `docs/STATUS.md` for the live picture.

## v670 (Doc truth rebaseline + play shell V0–V6)

- **VERSION.txt → v670**; dynamic version tests (`test_version_truth.py`); v666 snapshot archived.
- **Canonical docs:** `docs/README.md`, `docs/STATUS.md`, `docs/product/CURRENT_SCOPE.md`, `docs/operations/WINDOWS.md`, `docs/operations/CMD_LEGACY.md`.
- **`.gitignore`**; repo hygiene guards; **play_launcher_v1** (fixes stale :8080 502).
- **Archive:** 51× V8–V36 docs → `docs/archive/development-v8-v36/`; 27 agent reports → `docs/archive/agent-reports/`.
- **Reports layout:** `reports/latest/`, `playtests/`, `releases/` + README; stale root report paths fixed.
- **Player UI:** modular `aurion_web/` (attention rails, ui/home, ui/world, asset path fix).
- **Tests:** `test_ui_runtime_smoke_v1.py`, `test_play_ui_static_complete_v1.py`, archive layout guards.

## v666 (Open Alpha phases A→G complete)
- Phase G: `market_session_route.py` (POST market/create + market/accept).
- Phase B packet: `HUMAN_PLAYTEST_5P_V666.md` (ready, not executed).
- Phase B readiness gate: `tools/phase_b_readiness_gate_v1.py` → `PHASE_B_READINESS_READY`.
- Docs truth: `tests/test_docs_truth_v666_archive.py`; repo hygiene: `reports/V666_REPO_HYGIENE.md`.
- Curl smoke default workdir fixed (outside repo root, like game_selfcheck).
- **Docs/CMD unification:** `docs/INDEX.md`, `docs/COMMANDS_HUMAN.md`, `AURION.cmd verify rc|full`, version snapshots archived to `versions/archive/`.
- Docs: `OPEN_ALPHA_PHASES_COMPLETE_V666.md`, `KNOWN_LIMITATIONS_ALPHA.md` v666.
- release_candidate_gate uses `pytest -n auto`.

## v665.1 (Test lane hygiene + Phase G market routes)
- Disable API rate limit in test lane via `AURION_DISABLE_RATE_LIMIT`.
- Gate classification: `canonical_play` kwarg for confused-player / first-screen classifiers.
- Regenerated `tests/TEST_MANIFEST.json` + `docs/GOLD_0.md`.
- Phase G: `market_api_route.py` (create_offer/list_offers/accept_offer) + `market_read_route.py`.
- CI: `test_deep_progression_autoplayer_v1`, extended release_candidate_gate.

## v665 (Loot loop — salvage + craft one-click)
- Salvage suggestion + demo loot hook; craft-from-shards suggestion.
- player_flow drives t2_salvage_hero_gear / t2_craft_from_shards quick routes.
- Deep progression autoplayer (200 steps) with market/dungeon/salvage/craft metrics.

## v664 (Second loop — market + dungeon one-click)
- NPC trader market offer (deterministic rate) + player create/accept quick routes.
- Dungeon enter one-click from map_guidance suggestion.
- player_flow quest chain drives market/dungeon CTAs.

## v663.1 (First session clarity — Phase C)
- `claim_reward` never dropped from player_flow action cap.
- play.html: first-10-min plan, reward panel, next-step panel, secondary claim CTA.
- Confused-player + first-screen gates now audit canonical play.html.

## v663 (Open Alpha release rebaseline)
- Forbidden-pattern hygiene: `claim_suggestion_v1` tile-key parsing without silent except/continue.
- Entrypoint: `game_selfcheck.py` direct-script path bootstrap; canonical = `AURION.cmd verify`.
- Version metadata rebaseline: `VERSION.txt`, status docs, `reports/V663_RELEASE_REBASELINE.md`.

## v480 (RC discipline + friend-test + balance contract + Season0 playbook + public demo bundle)
- Release discipline: deterministic RC0/RC1 build (`tools/release/build_rc_bundle.py --rc RC1`) with expanded script set.
- Friend-test hardening: `RUN_BETA.cmd` now serves Web UI via `--web-root` and opens `/game` landing.
- /game landing: Start (guest), Auto 60s, Reset, Export Season (dev), Support bundle download.
- Support bundle: one-click zip export with logs + proof pointers + replay id (deterministic zip).
- Balance fun ranges: multi-scenario balance contract (guard against “technically ok but dead gameplay”).
- Season0 playbook + scripts: `START_SEASON0.cmd`, `END_SEASON0.cmd`.
- Public demo bundle builder: `tools/release/build_public_demo_bundle.py`.

## v479
- Economy pressure fields in HUD + UI.
- PvP rating loop (deterministic ELO-light) and season rewards.
