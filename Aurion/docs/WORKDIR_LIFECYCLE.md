# Workdir lifecycle (MVP)

## Single source of truth (bootstrap)
Workdir se inicializuje jen přes init runner:

```cmd
python tools\game_tick_runner.py <workdir> --init --seed 1 --ticks 0
```

## Atomic tick commit (no half-written files)
- Core JSON soubory (`world.json`, `players.json`, `villages.json`, `audit.json`, …) se zapisují atomicky: nejdřív do `*.tmp`, pak `os.replace()`.
- To zaručuje, že po pádu procesu nezůstane „useknutý“ JSON.

## Strict crash hygiene
- Pokud `AURION_TICKER_STRICT=1` a v workdir zůstaly `*.tmp` soubory (znak crashu během zápisu), tick runner failne s jasnou chybou `workdir_pending_tmp`.
- Prakticky: prod failuje hlasitě, dev může ručně uklidit workdir.

## Snapshots
- Každých 60 ticků (default) vznikne snapshot:
  - `snapshots/tick_<NNNNNN>/world.json`
  - `snapshots/tick_<NNNNNN>/players.json`
  - `snapshots/tick_<NNNNNN>/villages.json`
  - `snapshots/tick_<NNNNNN>/audit.json`
- Žádné zipování za běhu.

## Invariant fail report
- Pokud tick spadne na `GameError` nebo exception, zapíše se:
  - `reports/invariant_fail_<tick>.json`
  - obsah: `code`, `message`, `tick`
