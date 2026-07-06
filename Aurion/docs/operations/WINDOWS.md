# Windows — co dělat

> Jeden mentální model. Vše ostatní je v `cmd_legacy/` nebo `scripts/windows/`.

## Čtyři příkazy

Spouštěj z kořene repa (`Aurion\`). Forma: **`AURION.cmd <akce>`** — v nápovědě zkráceně `AURION play`.

| Příkaz | Kdy | Co to dělá |
|--------|-----|------------|
| **`AURION.cmd play`** | každý den (99 % času) | Spustí hru → http://127.0.0.1:8080/play.html (`tools.play_launcher_v1`) |
| **`AURION.cmd stop`** | když visí **502** nebo porty | Uvolní porty 7070 / 8080 / 8098 (`STOP_AAA_PORTAL.cmd`) |
| **`AURION.cmd verify`** | po změně kódu (~3–8 min) | Rychlá dev kontrola (`python -m tools.run_dev_tests_v1`) |
| **`AURION.cmd rc`** | před merge (~5 min) | Release candidate gate |

Stejné jako verify: **`AURION.cmd dev`**.

První spuštění jednou: **`SETUP_FIRST_TIME.cmd`**

Double-click na **`AURION.cmd`** otevře menu — volba **1 = PLAY**.

## Stub režim hry

Pokud hra běží v **stub** režimu, UI používá dočasnou náhradu plné verze (session `localStorage`). Plná verze se načte až po normálním startu stacku přes `AURION.cmd play`.

## Když něco nejede

| Problém | Řešení |
|---------|--------|
| **502 Bad Gateway** na play | `AURION.cmd stop`, pak znovu `AURION.cmd play` |
| Port obsazený | Zavři staré okno **AURION_PLAY** nebo `AURION.cmd stop` |
| Vesnice se nenačte | Počkej na `[PLAY] Stack ready`, pak Ctrl+F5 |

## Pokročilé (nemusíš denně)

- `AURION.cmd start` nebo `portal` — celý portal (Web + Studio + Game)
- `AURION.cmd verify legacy` — starý T0+T1 gate
- `AURION.cmd verify full` — celý pytest (~12 min)
- Staré `.cmd` skripty: [CMD_LEGACY.md](CMD_LEGACY.md)

**Python (libovolné OS):** `python -m tools.run_dev_tests_v1` · `python -m tools.release_candidate_gate_v1`
