# Deploy notes — session 2026-06-10

## Stav: kód hotový, čeká na 4 příkazy (regen + restart + testy)

Po změnách v této session je potřeba spustit (v repo rootu):

```cmd
python tools/tests_manifest.py
python scripts/freeze_manifest.py --write
```

Pak restart Game API (běžící proces má starý CORS allowlist bez portu 7777):

```cmd
AURION_START.cmd stop
set AURION_DEV_MODE=1
set AURION_AUTOTICK_ON_COMMAND=1
AURION_START.cmd play
```

Finální verifikace:

```cmd
python -m pytest tests/ -q -m "not longrun"
```

## Co se v session změnilo

### clients/game_api/service.py
- `quick/build` → `VILLAGE_BUILD_START` (BUILD je legacy-disabled)
- `quick/*` handlery: auto-tick blok (AURION_AUTOTICK_ON_COMMAND=1)
- Nový DEV endpoint `POST /api/game/dev/tick?n=N` (max 50, jen AURION_DEV_MODE=1)
- CORS allowlist: + http://127.0.0.1:7777, http://localhost:7777

### aurion_web/game/phaser_game.html (hlavní klient)
- FIX: duplicitní `const gx` v _renderMap (SyntaxError, hra se nespouštěla)
- FIX: `occupied_by` je village id, ne player id (vlastní vesnice byla "enemy")
- API base: same-origin v produkci, localhost jen pro dev (7070/7777/file)
- Dungeon POI: propouští se z mapy, klik → Enter Dungeon → Battle (coords)
- Scout: reálný POST /api/game/quick/scout (SCOUT_SEND)
- HUD: 5s server sync (resources/keys/buildings/troops), goldDelta offset
- HUD: Studio CTA link (funnel hra → SaaS Studio, utm_source=game)
- Onboarding goal banner: farma → klíč → dungeon
- Inventory: reálná data (items_fungible + inventory.stash)
- Battle: tier scaling (enemies podle dungeon_run.tier), tier label
- Battle: DUNGEON_RAID posílá skutečný počet militia
- Village: Troops počet + Train +5 Militia (quick/train)
- WorldMap: Top players leaderboard panel (GET /api/game/leaderboard)
- Hero auto-create při bootu (HERO_CREATE, pokud /api/game/hero → exists:false)

### aurion_web (ostatní)
- battle.html, studio/crypto.html, studio/referral.html: same-origin API base
- index.html: "Play Now" CTA přímo na phaser_game.html

### tests/test_phaser_game_v1.py
- 4 testy aktualizovány na reálné endpointy (quick/build, dungeon_run/DUNGEON_RAID,
  market/list_offers) → NUTNÝ regen TEST_MANIFEST.json

### Workdir (../_aurion_work_root/game_work)
- world_config.json: dungeon.run_enabled = true (bylo false — dungeon runy nešly)

## Vlna 2 (stejný den) — E2E lane + Travel + DAO + P2E surface

### tests/test_game_http_e2e_smoke_v1.py (NOVÝ — regen manifest nutný!)
- `test_game_http_e2e_core_loop`: boot→me→status→quick/build→ticky→farm=1→mapa
  (81 tiles + dungeon POI)→market→hero→dungeon_run→DUNGEON_RAID→leaderboard→
  REGRESE: druhý beta/start neresetuje svět
- `test_game_http_travel_flow`: profile px/py → TRAVEL_START → dojezd →
  DUNGEON_ENTER projde travel gate
- `test_game_http_dao_flow`: propose END_SEASON → listed → druhý hráč vote yes → zapsáno
- `test_game_http_dev_tick_endpoint`: dev-gate 403 / advance N

### clients/game_api/service.py (další změna → GOLD_0 regen!)
- /api/game/profile: + px/py (roaming pozice z players.json) + travel struct

### aurion_web/game/phaser_game.html
- apiPost posílá X-AURION-SESSION header (PRODUKČNÍ FIX — body token se mimo
  localhost ignoruje, zápisy by padaly 403)
- Travel UI: „@" marker pozice, akce „Travel here" (TRAVEL_START), ETA banner
- DAO scéna + HUD tab: GET /api/dao/proposals, vote yes/no, propose END_SEASON
- P2E: HUD ukazuje wallet balance (GET /api/wallet/balance, ledger truth)

## Známé limity (vědomá rozhodnutí)
- Market nákup = optimistic local (server market je resource↔resource trading,
  ne NPC item shop); list_offers jde ze serveru
- Battle animace = lokální demo simulace; výsledek se reportuje přes DUNGEON_RAID
- dev/tick + auto-tick jsou DEV ergonomie; produkce má vlastní ticker
