# Aurion Open Beta Playbook

Praktický checklist od lokálního ověření až po public beta provoz.

## TL;DR — E2E hráčský flow (Travian-like UI)

### Varianta A: nejrychlejší lokální hraní (1 proces)

1) Spusť:

```powershell
.\RUN_PLAY.cmd
```

2) Otevři UI (Game API zároveň servíruje MiniApp):
- UI: `http://127.0.0.1:8098/`
- Health: `http://127.0.0.1:8098/api/health`

3) V UI klikni:
- **New Game**
- pak **⚡ Auto: New player (60s)**

### Varianta B: plný open beta stack (víc oken)

1) Spusť open beta stack:

```powershell
.\RUN_OPEN_BETA.cmd
```

2) Otevři UI:
- MiniApp UI: `http://127.0.0.1:8088/`
- Game API health: `http://127.0.0.1:8098/api/health`

3) V UI klikni:
- **New Game**
- pak **⚡ Auto: New player (60s)**

Výsledek (do ~60s): village → postaví farm → natrénuje jednotky → útok na NPC → report + replay.

4) Rychlé ověření bez čtení logů:

```powershell
.\RUN.cmd smoke_all
```


## FÁZE 1 — „jedno tlačítko = release ready“

1) Lokální workdir pro betu (mimo repo)
- Windows příklad: `C:\aurion_workdirs\beta_v181`

2) Hard gate (bez runtime)
```bash
python -m compileall .
pytest -q
```

3) Release gate bez runtime
```bash
python tools/release_gate.py
```
Cíl: `RELEASE GATE OK`.

4) Blackout gate (offline, deterministické „imaginary players“)

Spusť offline blackout suite dřív než pozveš lidi. Simuluje bot hráče a failne na
typických minách (missing village, invalid commands, tick crash).

PowerShell:

```powershell
.\VERIFY_BLACKOUT.cmd
```

Reporty se zapisují do blackout workdiru: `...\reports\blackout_smoke.json`.

## FÁZE 2 — Runtime gate (stack běží)
5) Nastartuj beta stack: `.\RUN_BETA_STACK.cmd`
6) Ověř BASE URL přes `/api/status` nebo `/api/game/ops/status`.
7) Runtime release gate:
```bash
python tools/release_gate.py --base http://127.0.0.1:8098 --workdir C:\aurion_workdirs\beta_v181 --players 50 --offers 10 --minutes 2
```

## FÁZE 3 — Backup & recovery + moderace
7) Backup cadence:
```bash
python tools/backup_workdir.py --workdir C:\aurion_workdirs\beta_v181 --keep 20
```
8) Repair (first aid):
```bash
python tools/repair_reconcile_all.py --workdir C:\aurion_workdirs\beta_v181
python tools/economy_invariants.py --workdir C:\aurion_workdirs\beta_v181
```
9) Moderace (CLI):
```bash
python tools/moderation.py --workdir C:\aurion_workdirs\beta_v181 lock_player badguy
python tools/moderation.py --workdir C:\aurion_workdirs\beta_v181 rename_player badguy Banned_01
python tools/moderation.py --workdir C:\aurion_workdirs\beta_v181 hide_offer offer_123
python tools/moderation.py --workdir C:\aurion_workdirs\beta_v181 wipe_player badguy
```

## FÁZE 4 — Sezóna: dry-run, export, wipe
10) Season dry-run:
```bash
python tools/season_dry_run.py --workdir C:\aurion_workdirs\beta_v181
```
11) Export metrik:
```bash
python tools/metrics_daily_build.py --workdir C:\aurion_workdirs\beta_v181
```

## FÁZE 5 — Public beta contract (NESAHAT)
12) Zamkni veřejné API kontrakty (backward compatible):
- /api/game/beta/start
- /api/game/me
- /api/game/world_map
- /api/game/command
- /api/game/reports/*
- /api/game/market/*
- /api/game/alliances/*
- /api/game/quests
- /api/game/activity
- /api/game/ops/status

13) Zamkni state schemas (pouze přidávat klíče):
- players.json
- villages.json
- market.json
- alliances.json
- npc_state.json
- trade_events.jsonl
- activity_events.jsonl

## Open Beta gates (quick confidence)

Run this before you test Telegram or share anything:

- `VERIFY_OPEN_BETA_GATES.cmd`

It runs:
- blackout smoke (offline)
- API smoke (in-process)
- determinism gate (blackout twice, compare truth)

If any gate fails, do not proceed until it is fixed.


## V37: Blackout suite

- VERIFY_BLACKOUT.cmd (smoke)
- VERIFY_BLACKOUT_BALANCE.cmd (longer)
- VERIFY_BLACKOUT_SOAK.cmd (very long)
- VERIFY_OPEN_BETA_GATES_FULL.cmd (smoke + api + determinism + balance)

Blackout report fields now include: commands.written_total, commands.rejected_ratio, economy.resource_cap, economy.cap_pressure_index.


## V38: Balance loop (X steps ahead)

Goal: stop guessing. Run deterministic bots, collect clean metrics, tune in small steps.

Daily gate (fast):
- `VERIFY_OPEN_BETA_GATES.cmd`

Before inviting a human (stronger):
- `VERIFY_OPEN_BETA_GATES_FULL.cmd`
- `VERIFY_BALANCE_LOOP.cmd`

Trend inspection (ops-only):
- `VERIFY_BLACKOUT_BALANCE_TREND.cmd`

Target bands (practical):
- attacker winrate: 0.55–0.75
- rejected ratio: <= 0.20
- cap pressure index: <= 0.60

If you miss targets, change ONE thing, rerun `VERIFY_BALANCE_LOOP.cmd`, repeat.

## V38 BALANCE LOOP

Cil
- gate pro Open Beta pred pozvanim lidi
- rychly obraz o combat a economy bez UX vlivu
- historie metrik v JSONL pro trend sledovani

Spusteni (Windows)
1) rychly gate (smoke, api, determinismus)
   .\VERIFY_OPEN_BETA_GATES.cmd

2) balanc loop (balance profil, reset, historie)
   .\VERIFY_BALANCE_LOOP.cmd

3) soak loop (dlouhy beh, reset, historie)
   .\VERIFY_BALANCE_SOAK_LOOP.cmd

Vystupy
- reporty: game_work_blackout\reports\blackout_<profil>.json
- historie: game_work_blackout\ops\blackout_history.jsonl

Jak to cist
- combat.attacker_winrate: cil 0.55 az 0.75
- commands.rejected_ratio: cil pod 0.20
- economy.cap_pressure_index: cil pod 0.50

Pravidlo
- zmeny v combat nebo economy se delaji jen kdyz balance profil zlepsi aspon 1 z cilovych metrik bez zhorseni ostatnich.
