# Public Playtest Runbook

Tento dokument popisuje, jak spustit a otestovat hru pro veřejný playtest.

## v706 restart checklist (EN + Travian shell)

Before judging UI changes after a sprint:

1. **Restart the launcher** (stop `RUN_MINI_APP.cmd` / game API process completely).
2. **Hard refresh** the browser: `Ctrl+F5` on `play.html?v=v706`.
3. **New guest session**: use **New Game** / `beta/start` — do not reuse an old workdir with Czech `reports/*_last_action.json`.
4. **First-hour loop**: Village fields → build farm → Map → scout → raid → Reports scene tab → replay (no JSON) → claim reward.

If Czech text still appears after the above, file a bug — the server is not running the current build.

## Požadavky

- Windows 10/11
- Python 3.10+
- PowerShell

## Rychlý start

1. **Spusť stack:**
   ```powershell
   .\RUN_MINI_APP.cmd
   ```

2. **Otevři UI:**
   - http://127.0.0.1:8088/

3. **Nový hráč:**
   - Klikni na **▶ New Game**
   - Zadej jméno hráče a vesnice
   - Vyber spawn pozici na mapě
   - Potvrď registraci

## Quest chain

1. **Quest 1:** Build farm
   - Postav farmu (Build → farm)
   - Počkej na dokončení (build queue)
   - Claim reward

2. **Quest 2:** Train militia
   - Vytrénuj alespoň 1 militia (Train → militia)
   - Počkej na dokončení (train queue)
   - Claim reward

3. **Quest 3:** Season ready
   - Otevři leaderboard
   - Proveď akci, která změní score (battle win nebo trade accept)
   - Uvidíš svůj rank zvýrazněný
   - Claim reward

## Market trade

1. **Vytvoř nabídku:**
   - Market tab → Create Offer
   - Vyber resource a množství
   - Nastav cenu
   - Submit

2. **Přijmi nabídku:**
   - Market tab → Browse Offers
   - Vyber nabídku
   - Accept

## Alliance objective

1. **Vytvoř nebo se připoj k alianci:**
   - Alliance tab → Create/Join
   - Zadej tag (2-5 znaků A-Z0-9)

2. **Přispěj k objektivu:**
   - Dokonči trades nebo vyhraj battles
   - Sleduj progress v Alliance panelu
   - Po dokončení objektivu claim reward

## Leaderboard

- Leaderboard tab zobrazuje top hráče a aliance
- Score se aktualizuje po každé akci (battle win, trade accept)
- Tvůj rank je zvýrazněný

## PvE (NPC attacks)

1. **Útok na NPC:**
   - Map tab → najdi NPC vesnici (npc_1, npc_2, npc_3)
   - Attack wizard → vyber jednotky
   - Submit attack
   - Počkej na battle report

2. **NPC typy:**
   - **Raid:** rychlé, malý loot, nižší obrana
   - **Caravan:** loot na cestě, nižší obrana
   - **Fortress:** těžké, velký loot

3. **NPC tiery:**
   - **T1:** základní obtížnost a loot
   - **T2:** střední obtížnost a loot
   - **T3:** vysoká obtížnost a loot

## Buildings

- **Farm:** produkce food
- **Barracks:** unlock + train speed
- **Warehouse:** zvyšuje resource cap
- **Wall:** defense bonus v battle

## Units

- **Militia:** základní jednotka
- **Archer:** vyžaduje barracks lvl >= 1
- **Scout:** zkracuje travel time pro ATTACK

## Session checklist

- [ ] Build farm
- [ ] Build barracks
- [ ] Train militia
- [ ] Train scout
- [ ] Attack NPC T1
- [ ] Attack NPC T2
- [ ] Create market offer
- [ ] Accept offer

## Troubleshooting

- **UI nefunguje:** Zkontroluj, že API běží na http://127.0.0.1:8098/
- **Commands se neaplikují:** Zkontroluj, že ticker běží
- **Reports se nezobrazují:** Počkej na dokončení battle/trade eventu

## Verifikace

Spusť testy pro ověření funkcionality:
```powershell
python -m pytest tests/test_play_15min_session_loop.py -v
```
