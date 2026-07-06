# PLAYER JOURNEY (SSOT)

This is the **player-facing truth** of Aurion Game.
If UI and backend disagree, this document wins.

## Core principles
- World is **tick-based** and **deterministic**.
- Every action uses a stable **client_request_id** (idempotence).
- Major actions emit **reports** (battle/dungeon/expedition/season/dao/shop).
- DAO and Wallet are **optional** surfaces; the core classic village-strategy loop must remain playable without them.

---

## 1) First run (Telegram Mini App)

### 1.1 Registration (first-ever entry)
Player must provide:
- Player name (legacy field: `nickname`)
- Village name
- Faction (alpha)
- Spawn tile (x,y)

Flow:
1. Open mini app.
2. If `/api/game/me` shows no village, UI shows Registration.
3. Step 1: enter names + choose faction.
4. Step 2: open map preview and select an empty tile.
5. Step 3: confirm and submit REGISTER.

Backend:
- POST `/api/game/register` queues `REGISTER` command.
- The command MUST include `client_request_id`.
- Registration is applied by tick.

### 1.2 After registration is applied
Player now has:
- One village at selected spawn.
- Protection window (newbie shield).
- Initial seen tiles.

---

## 2) First 60 minutes loop (MVP)

Goal: player must experience the full classic strategy loop fast.

1. Build: create farm or resource building.
2. Train: queue militia/archer.
3. Action: attack a nearby NPC OR run an expedition.
4. Result: read report + (for battles) replay timeline.

Success signal:
- Player sees at least one report and understands cause→effect.

---

## 3) Daily loop (sustained play)

### 3.1 Core loop
- Build/upgrade.
- Train/recruit.
- Scout + map decisions.
- PvE: dungeons/expeditions for loot.
- Market: trade resources/items.

### 3.2 Optional loops
- DAO: vote/apply ruleset changes.
- Wallet: track balance from ledger.
- Shop: cosmetic-only purchases.

---

## 4) Midgame loop (meta)

- Join/create an alliance.
- Contribute to region objectives.
- Compete for dominance score.
- Prepare for season end rewards.

---

## 5) Season end

At season end:
- A season end report is written.
- A deterministic archive is produced.
- Rewards are minted via internal ledger.


---

## 2) First 60 minutes (MVP loop)

Goal: player sees a complete loop in under an hour.

1. **Build**
   - Start with Farm/Lumberyard/Clay Pit/Iron Mine.
   - Use build queue; costs and timing are enforced.

2. **Train**
   - Train basic units (militia/archer) through the training queue.
   - Training completion is tick-based.

3. **Scout & Attack (NPC)**
   - Scan area (fog-of-war) and identify a target.
   - Send an attack job; travel resolves on arrival tick.

4. **Read the report + replay**
   - Combat produces a deterministic replay timeline.
   - Player can inspect tactics effects and outcomes.

---

## 3) Daily loop (content + economy)

A player can pick any mix of loops below.

### 3.1 PvE Dungeon loop
- Find a dungeon POI on the map.
- Enter if requirements are met (tier/key gating + cooldown).
- Resolve → report + losses + rewards.
- Loot can be salvaged into shards → crafting/upgrade.

### 3.2 Text expedition (DnD-style)
- Choose a template expedition.
- Make choices; outcomes are deterministic.
- Rewards/losses are routed through the ledger.

### 3.3 Economy loop
- Harvest resources via buildings/workers.
- Pay upkeep/fees/taxes (governor-controlled, integer-only).
- Use market to trade; atomic swap + dedupe + fees.

### 3.4 Social/meta loop
- Join or create an alliance.
- Contribute to alliance objectives and region control.
- Treasury and objectives route through the ledger.

---

## 4) Optional systems (not required to play)

### 4.1 DAO (optional)
- Players may ignore DAO completely.
- If used: proposals/votes can apply ruleset patches with guardrails.

### 4.2 Wallet & shop (optional)
- Wallet is derived from the write-only ledger (projection).
- Shop purchases are cosmetic-only and produce ledger receipts + reports.

---

## 5) Season lifecycle

- The world runs in seasons.
- Season end produces:
  - `reports/season_end_<id>.json`
  - `archives/season_<id>.zip` (deterministic)
  - season rewards (via ledger)
- Auto-freeze is opt-in via config; MVP mode continues auto-rotation without freezing by default.
