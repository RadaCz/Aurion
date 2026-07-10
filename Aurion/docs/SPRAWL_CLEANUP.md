# Sprawl cleanup — stav a bezpečná mapa řezů

_Vytvořeno 2026-06-29. Cíl: udělat AI-agent sprawl čitelným, aby budoucí řez byl rozhodnutí na 5 minut, ne archeologie._

## Hotovo (2026-06-29)

- **Git obnoven.** Root v36 měl prázdný `.git`. Repo tehdy sedělo v `Aurion/`. _(Aktualizace 2026-07-10: git root je nyní v36 složka, větev `main`, remote `origin` = github.com/RadaCz/Aurion.)_
- **`.gitignore` rozšířen** o scratch dirs (`_tmp_*`, `tmp`, `logs`) a `_auth/` (lokální user data — nepatří do gitu).
- **Disk balast smazán:** `_video_tools_pkgs` (153 MB), `_aurion_work_root` (30 MB), `_video_review_frames` (11 MB), `Aurion.zip` (24 MB), scratch dirs. ≈ **220 MB**.
- **Staré evidence-docs → `docs/archive/root-cleanup-2026-06/`** (7 souborů: v598/601/602 reporty, scoreboard, deploy notes, autopilot, live-organism).

## Klíčové zjištění: sprawl je „nosný"

Root skripty a gate **drží testy** — gate testy doslova tvrdí `root_cmd_exists("RUN_*.cmd")` a importují `tools/*_gate_v1`. Nelze tedy „uklidit přesunem". Čísla:

- **1059** test souborů — **většina kryje chování core/studio/game (POKLAD, nemazat).**
- **~120** je procesní lešení: 55× *gate*, 21× *alpha*, 20× *truth*, 13× *beta*, 10× *phase*, 8× *telegram*, 6× *matrix*, + one-off (*opus_4_8*, *repair v34/p1*, *bot lane*).
- **301** `tools/*.py`, z toho **41 gate**, uspořádaných do **pyramidy** (agregátor volá listy).

## Gate pyramida (agregátory → listy)

| Agregátor (volá N gate) | N | Povaha |
|---|---|---|
| `aurion_online_ready_gate_v2` | 7 | release readiness |
| `unified_product_alpha_gate_v1` | 6 | game+studio dohromady |
| `closed_alpha_gate_v1` | 5 | alpha master |
| `opus_4_8_closed_alpha_complete_v1` | 4 | **one-off** (snapshot session) — pozor: volá ho `auto_closed_alpha_candidate_v1` |
| `open_beta_candidate_gate_v1` | 4 | beta readiness |
| `closed_alpha_1_1_gate_v1`, `world_v1_gate` | 4 | |
| `telegram_alpha_gate_v1`, `closed_alpha_1_gate_v1` | 3 | |

## Pravidlo bezpečného řezu

> **Řež shora dolů a po celých vertikálách.** Smaž `tool` + jeho `RUN_*.cmd` + jeho `test_*` jako JEDEN commit. List gate smaž až když ho **žádný agregátor neimportuje** (`grep -rl "from tools.<x>"`). Po každém řezu spusť `python -m pytest -k "<klíč>"` (musí sebrat 0) a `AURION verify`.

## ⚠️ Ověřeno 2026-06-29: čisté listy prakticky neexistují

Pokus o první řez (bot lane) ukázal, že i „nejbezpečnější" kandidát je **wired do živé CI**:
`scripts/ci_quick.py` importuje `tools.bot_lane_run` a čte `bot_lane_baseline_v1.json`;
`auto_closed_alpha_candidate_v1` importuje 4 boty. Smazat = rozbít quick CI lane.

**Závěr:** sprawl nejde osekávat po listech — je to graf, kde skoro vše vede do agregátoru
(`auto_closed_alpha_candidate`, `ci_quick`, `*_alpha_gate`). Reálný úklid = **rozhodnutí
shora**: „chceme vůbec ještě alpha/beta/CI-candidate mašinerii?" Pokud ne, smazat celý
agregátor + jeho strom najednou (velký, ale čistý commit). Dokud agregátory žijí, listy drží.

## Doporučené pořadí příštích řezů (od nejbezpečnějšího)

1. **Bot lane** (`boredom_proxy_bot`, `confused_player_bot`, `one_more_click_bot`, `synthetic_player_lab`) — ⚠️ **BLOKOVÁNO**: nejdřív odpoj `ci_quick.py` + `auto_closed_alpha_candidate_v1`.
2. **UI repair gates** (`ui_runtime_console_p1_repair`, `ui_runtime_flow_p1_repair`, `ui_runtime_flow_v34_repair`) — jednorázové opravy konkrétních minulých session.
3. **opus_4_8 master gate** — ale nejdřív odpoj `auto_closed_alpha_candidate_v1`.
4. **Konsolidace alpha/beta gate** — `closed_alpha`, `closed_alpha_1`, `closed_alpha_1_1`, `open_beta`, `unified_product` se překrývají. Zvážit sloučení do jednoho `release_gate`.

## NEDOTÝKAT SE (poklad)

- `aurion_core/` (locked core, axiomy), `game/` truth+ticks, `studio/` money-path.
- Behaviorální/contract testy core/studio/game.
- Kanonické gate: `verify`, `release_candidate_gate`, `game_selfcheck`, `play_html_golden_loop`.

## Backup riziko (akce pro majitele)

~~Git je jen lokální, bez remote~~ **VYŘEŠENO (2026-07-06):** privátní GitHub remote existuje (`origin` = github.com/RadaCz/Aurion, větev `main`). Zbývající riziko: necommitnutá a nepushnutá práce je pořád jen na tomto disku — pushovat po každém slice.
