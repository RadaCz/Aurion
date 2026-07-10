# Repo Consolidation Audit — v709 (2026-07-10)

**Jen návrh — nic z tohoto dokumentu nebylo smazáno ani přesunuto.** Mazání = po jednom vertical-slice commitu dle `docs/SPRAWL_CLEANUP.md`, každý až po schválení Radkem a po ověření grep-důkazem níže. Baseline v době auditu: plná suita zelená.

Metodika: sken referencí přes `tools/*.py`, `tests/**`, `scripts/**`, `clients/**`, `game/**`, `studio/**`, root `*.cmd|*.sh|*.py`, `Makefile`, `.github/**`, `docs/**/*.md`. Kandidát = nula referencí mimo sebe sama.

## Grep-důkaz (spustitelný, pro každého kandidáta)

Pro tool `<mod>` (očekávaný výstup: žádný řádek mimo `tools/<mod>.py` samotného):

```powershell
Set-Location Aurion
git grep -n -e "tools.<mod>" -e "tools/<mod>" -- ':!tools/<mod>.py'
```

Pro skript `<name>.sh` (očekávaný výstup: nic):

```powershell
git grep -n "<name>.sh" -- ':!<name>.sh'
```

Ověřeno hromadně 2026-07-10 (scan skript, korpus výše): všechny řádky v tabulkách níže měly **0 externích referencí**.

## Kategorie 1a — tools/*.py bez jediné externí reference (30 souborů, ~230 KB)

| tools/<mod>.py | B | Povaha / proč bezpečné |
|---|---|---|
| `c8_3_defense_consequence_gate_v1` | 30 024 | one-off C8.3 gate; RUN wrapper neexistuje, nikdo neimportuje |
| `d2_gear_browser_gate_v1` | 23 960 | one-off D2 browser gate (D2 zavřeno) |
| `d3_squad_gear_browser_gate_v1` | 20 277 | one-off D3 browser gate (D3 zavřeno, crown-jewel test je jinde) |
| `30min_fun_gate` | 13 383 | stará fun metrika, bez wrapperu i testu |
| `_en_copy_v705` | 12 521 | jednorázová EN-copy migrace v705 (hotovo) |
| `gen_content_v1` | 9 936 | generátor obsahu, obsah je vygenerovaný a tracked |
| `extract_play_client_v0` | 8 709 | v0 extraktor klienta (klient dávno modulární) |
| `verify_runtime_proof` | 7 656 | stará proof vrstva (proof UI demontováno) |
| `tests_manifest_report` | 6 622 | reportovací sesterský skript `tests_manifest` (ten je živý, tento ne) |
| `_d131_stage_v1` | 6 551 | session staging helper (D1.3.1 zavřeno) |
| `aurion_online_ready_gate_v1` | 6 275 | nahrazeno `aurion_online_ready_gate_v2` (v2 je importované, v1 ne) |
| `c821_stage_fixup_v1` | 6 053 | session staging helper (C8.2.1 zavřeno) |
| `content_validate` | 5 921 | starý validátor; nevolá ho gate ani test |
| `game_happy_path` | 5 451 | předchůdce golden-loop gate |
| `ops_analyze` | 4 927 | ops analýza z organism éry |
| `battle_balance_sweep` | 4 411 | jednorázový balance sweep |
| `season_export` | 4 321 | season export bez konzumenta |
| `_d122_prepare_commits` | 4 321 | session staging helper (D1.2.2 zavřeno) |
| `validate_assets_manifest_px` | 4 242 | px validátor assetů, bez wrapperu/testu |
| `determinism_test` | 3 968 | ad-hoc determinism check (kryto testy `-m determinism`) |
| `c83_stage_defense_i18n` | 3 218 | session staging helper (C8.3 zavřeno) |
| `play_html_golden_loop_gate_v2` | 2 871 | experimentální flow-varianta; v1 je kanonická (guard-tested); v2 zmíněna jen v próze KNOWN_ISSUES |
| `truth_migrate` | 2 699 | jednorázová migrace docs |
| `_d122_filter_patch` | 2 574 | session staging helper |
| `repo_archive_migrate_v1` | 2 086 | jednorázová archivace docs (2026-06 hotová) |
| `_d122_service_only` | 1 416 | session staging helper |
| `run_vs1` | 1 408 | starý VS1 spouštěč (nahrazen `AURION.cmd play`) |
| `c821_clean_defense_i18n_v1` | 1 450 | session staging helper |
| `_d131_owner_backup_v1` | 1 003 | session staging helper |
| `gen_building_placeholders_v1` | 868 | jednorázový generátor placeholderů (nahrazeny SVG assety) |

Řez per SPRAWL_CLEANUP: 1 tool = 1 commit (tool + případný RUN wrapper + případný test — u těchto 30 wrapper ani test neexistuje, proto jsou nejbezpečnější vrstva).

## Kategorie 1b — root skripty bez reference (18 × `.sh`, ~5 KB)

`RUN_BOREDOM_PROXY_BOT.sh`, `RUN_BROWSER_CONSOLE_HARDENING.sh`, `RUN_CONFUSED_PLAYER_BOT.sh`, `RUN_FIRST_DAY_GUIDE_GATE.sh`, `RUN_FIRST_SCREEN_REWARD_GATE.sh`, `RUN_LOCAL_HTTPS_TRUTH.sh`, `RUN_LOCAL_ONLINE_TRUTH.sh`, `RUN_LOCAL_PROXY_DRYRUN.sh`, `RUN_ONE_MORE_CLICK_BOT.sh`, `RUN_PLAYTEST_60S_CONTRACT.sh`, `RUN_PRODUCT_JOURNEY_CONTRACT.sh`, `RUN_PUBLIC_GAME_PREFIX_ASSET_GATE.sh`, `RUN_SMOKE_CONTRACT.sh`, `RUN_SYNTHETIC_PLAYER_LAB.sh`, `RUN_TUNNEL_TRUTH.sh`, `RUN_UI_RUNTIME_CONSOLE_P1_REPAIR_GATE.sh`, `RUN_UI_RUNTIME_FLOW_V34_REPAIR_GATE.sh`, `RUN_UI_SCENE_POLISH_GATE.sh`

- Guard testy (`root_cmd_exists`) asertují `.cmd` soubory — na tyto `.sh` neukazuje žádný test ani skript (git grep proof výše).
- POZOR: samotné bot **tooly** (`boredom_proxy_bot`, `one_more_click_bot`, …) jsou ŽIVÉ (`scripts/ci_quick.py`, `auto_closed_alpha_candidate_v1` je importují) — mazat jen `.sh` obálky, ne tooly.
- Výjimka k zvážení: `RUN_TUNNEL_TRUTH.sh` je jediný tunel-runbook pro Move 2 (externí playtest) — doporučuji NEmazat, dokud neproběhne první veřejný playtest.

## Kategorie 1c — mrtvé soubory v rootu Aurion/ (tracked, triviální slice)

| Soubor | Velikost | Důkaz |
|---|---|---|
| `pytest_full.txt`, `pytest_full2.txt`, `pytest_full3.txt`, `pytest_fullsuite.out`, `pytest_fullsuite_v237.out` | 0 KB (prázdné dumpy) | `git grep -n "pytest_full"` → nic |

## Kategorie 2 — duplicitní / zastaralé docs a legacy (JEN OZNAČENO, mazání owner-gated)

| Cesta | Velikost | Poznámka |
|---|---|---|
| `clients/game_api/web_ui/` | 1 438 KB | legacy dvojče UI — mají na něj vazbu `--run-legacy` testy a `ui_runtime_flow_gate_v1`; smazání = velký koordinovaný řez (celá legacy lane najednou), ne teď |
| `clients/telegram_mini_app/` | 1 230 KB | legacy dvojče — tamtéž |
| `legacy_factory_src/` | 483 KB | v pytest.ini `norecursedirs`; grep na importy nutný před řezem |
| Monolith zálohy `.d122_*.bak`, `.d131_*.bak`, `.c83_stage_*.js` (root Aurion/, **untracked**) | ~4 400 KB | session zálohy z D1.2/D1.3/C8.3 (obsah dávno v commitech); po ověření `git log --oneline -- game/mvp/tick_runner.py` smazat z disku — největší rychlá výhra mimo git |
| `docs/root_md/` (PROJECT_STATUS, HOW_TO_PLAY_BETA, …) | ~30 KB | historické, 2026-07-10 dostaly banner; kandidát na `docs/archive/` |
| `AURION_INDEX.md` | 1 KB | deprecated redirect na docs/README.md |
| `AURION_STATUS.md` | 98 KB | archivní chronologie (odkazovaná ze STATUS.md — držet, nebo přesun do docs/archive + fix odkazů) |
| `PLAYTEST_REPORT.md`, `MVP_GDD_GAP_MATRIX.md`, `architecture_audit_598.md` | ~60 KB | datované snapshoty s bannerem; kandidáti na docs/archive/ |
| `versions/`, `RELEASE/`, `examples/`, `gold/`, `queue/`, `game_work_world_v1/` | ~430 KB | drobné; před řezem grep per dir (gold/ čtou golden testy — NEsahat) |
| `.ruff_cache/`, `.pytest_cache/` | ~1 000 KB | untracked cache — bezpečné smazat z disku kdykoli (regenerují se) |

## Kategorie 3 — největší ne-.git položky (stav 2026-07-10)

| Položka | Velikost | Stav |
|---|---|---|
| `Aurion/reports/` | 31,0 MB | z toho **30,2 MB = 140 × .png** — od tohoto auditu untracked (gitignore `reports/**/*.png`); soubory na disku zůstávají, `*.json`/`*.md` zůstávají tracked (čtou je testy) |
| `Aurion/tests/` | 15,4 MB | poklad — nesahat |
| `Aurion/game/` | 4,4 MB | truth — nesahat |
| `Aurion/tools/` | 4,0 MB | viz kategorie 1a |
| `Aurion/clients/` | 3,8 MB | z toho 2,7 MB legacy dvojčata (kat. 2) |
| root `_bot_lane_wr/`, `_a21_wt/` (v36) | 0,2 MB | runtime/worktree zbytky; `_a21_wt` prázdný — ověřit `git worktree list` a případně `git worktree prune` |
| `_aurion_work_root/` (v36) | 0 MB | smazáno tímto úklidem (bylo 13,6 MB; engine regeneruje) |

Poznámka k čerstvým klonům: žádný test nereferencuje `reports/**/*.png` (git grep 2026-07-10 → 0 hitů), takže untracknutí PNG čerstvý klon nerozbije.

## Část 3 — .git (~70 MB): OWNER-GATED, NEVYKONÁVAT

Reclaim vyžaduje `git filter-repo --path-glob 'reports/**/*.png' --invert-paths` + force-push; destruktivní (přepíše hashe, rozbije linked worktree i všechny klony, nutný re-clone); zálohovat a koordinovat s Radkem. Bez přepsání historie zůstávají PNG bloby v .git navždy — samotné untracknutí zmenší jen budoucí přírůstky.
