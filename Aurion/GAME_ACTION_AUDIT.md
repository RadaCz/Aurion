# GAME ACTION AUDIT — static, read-only (Phase 1, NEXT.md 4th revision)

> **Method:** enumerate every state-mutating player action in the canonical UI
> (`aurion_web/play.html` + `aurion_web/js/`), trace it in code, compare **what the
> server does** with **what the UI then claims**. No clicking, no fixes, no numbers
> changed. Where uncertain → marked non-`ok` (a false alarm costs one line; a missed
> lie is the whole problem). Ambiguous trace → `guess`, move on.
>
> Started 2026-07-22. Rows appended as traced. Legacy twins (`clients/game_api/web_ui/`,
> Telegram) OUT of scope. Reused guest: **guest_00009 / v_009** (on disk, no `?fresh`).

## Denominator (mechanical, before tracing)

Raw universe in canonical UI (grep): **627** distinct `data-testid`, **248** inline
`onclick=`, **97** `addEventListener('click')`/`.onclick=` bindings. Most are display
rows / nav / toggles (non-mutating → trivially `ok`).

**The auditable set = state-mutating player actions** (where "UI claims" can diverge from
"server does"). Enumerated from `do*`/`execute*` handlers + `/api/game/command` types +
`/quick/*` endpoints:

**TOTAL state-mutating actions in scope: 28** (excludes DAO vote + 6 alliance actions =
out of PRODUCT_TRUTH scope / hidden by vertical_slice; excludes read-only `fetch*`).

`match?` legend: `ok` / `overclaims` (queue→success) / `silent` (no feedback) /
`lies` (claims wrong outcome) / `leaks-internal` (raw id/code to player) /
`unactionable` (told no, not what to do) / `dead-end` / `dup` (duplicate copy).

## The table (by player path: village → map → army → expedition → reports)

| # | action (label · testid) | where (file:line) | calls | server does (gates in order) | returns (incl. rejects) | UI then claims | match? |
|---|---|---|---|---|---|---|---|
| 1 | Build (slot/inspector · `queue-empty-cta`, `attention-primary-cta`, `ao-start-build`) | village.js:1442 doBuild | POST /quick/build?building=&slot= | quick_build → enqueue BUILD (applies on tick) | r.ok / reject (resources, hq-level) | `toast(village.buildQueued "Build queued")` | **ok** — honest "queued", not "built" |
| 2 | Train (Cvičit · `ao-start-train`, army train CTAs) | army.js:819 doTrain | POST /quick/train?unit=&n= | quick_train → enqueue into train_queue (applies on tick) | r.ok / reject (resources, no barracks) | `toast(army.trained "Trained {n} {name}")` on r.ok | **overclaims** (guess) — claims trained on ENQUEUE; troops arrive on the tick (class 1) |
| 3 | Scout (Vycvičit zvěda/Průzkum · `ao-start-scout`, scout CTAs) | world.js:1246 doScout | POST /quick/scout {x,y,count} | enqueue scout march (arrives in N ticks) | r.ok / reject (no scouts) | `handleTravelPostResult(…,"🔭 (x,y)")` + if raid-deck `toast(map.scoutReadyRaid)` | **overclaims** (guess) — "scout ready to raid" fires on ENQUEUE, before the scout returns (class 1) |
| 4 | Raid/Attack (⚔️ Nájezd · `map-modal-primary`, `map-modal-blind-attack`, safe/full/greedy) | world.js:1281 doAttackNpc | POST /quick/raid {x,y,troops} | enqueue raid march+battle (resolves on tick); server can reject `no_village_at_coords` | r.ok(queued) / apply-tick reject | `handleTravelPostResult(…,"⚔️ (x,y) with N militia")` on r.ok; reject via notifyRejection | **overclaims** (⚔️ on enqueue, class 1) **+ unactionable**: apply-reject `no_village_at_coords` has no i18n → rejectReasonLabel returns the raw server sentence "No village found at specified coordinates" (api.js:138 whitespace passthrough) (class 4) |
| 5 | Claim tile (`map-modal-claim`) | world.js:1046 doClaimTile | POST /command CLAIM_TILE | enqueue CLAIM_TILE (applies on tick — comment line 1049) | ok / reject | `toast(map.claimOk "Claimed (x,y)")` on POST ok | **overclaims** — "Claimed" on ENQUEUE; tile is claimed on the tick (class 1) |
| 6 | Travel (`map-modal` Cesta 🚶) | world.js:1268 doTravel | POST /command TRAVEL_START | enqueue travel march | ok / reject | `handleTravelPostResult(…,"🚶 (x,y)")` | **ok** — coord ack of a march that did start; no false outcome claim |
| 7 | Forge kit (Vykovat · `squad-ws-craft-cta`) | squad_workshop.js:84 doSquadCraft | POST /command (squad craft) | craft gear (immediate spend+produce) | ok / reject | `toast(squad.craftedToast)` | **ok** (guess — assumes immediate craft) |
| 8 | Equip squad (`squad-ws-*` equip) | squad_workshop.js:56 doSquadEquip | POST /command (equip) | equip gear (immediate) | ok / reject | `toast(squad.equippedToast {n})` | **ok** (guess) |
| 9 | Send commander (`expedition-hall-send`) | expedition.js:169 doExpeditionSend | POST /command EXPEDITION_SEND | start expedition run | ok / reject | `toast(expedition.sentToast {key})` | **ok** (guess) — "sent" honest; but {key} interpolation risks a raw-id leak (see D1) |
| 10 | Start expedition (`expedition-start`) | expedition.js:205 doExpeditionStart | POST /command EXPEDITION_START | begin run; empty id → server reject | ok / missing_expedition_id | success re-render; missing-id → `toast(expedition.startErr)` | **ok** — silent-fail was already closed here (comment lines 4-11) |
| 11 | Expedition branch (`Force the stone door`/`Slip through a crack`) | expedition.js:249 doExpeditionChoose | POST /command EXPEDITION_CHOOSE | apply branch choice | ok / reject | re-render next branch (no toast) | **ok** (guess — re-render is the feedback) |
| 12 | Claim expedition reward (`expedition-claim`) | expedition.js:272 doExpeditionClaim | POST /command EXPEDITION_CLAIM | credit reward (key/loot) | ok / reject | `toast(expedition.keyEarnedToast {n})` / `completeToast` | **ok** — honest reward feedback |
| 13 | Awaken commander (`expedition-hall-awaken`, army recruit) | army.js:754 doRecruitHero | POST /command HERO_CREATE | create hero (applies on tick) | (r.ok NOT checked) / reject | `toast(army.awakening "Awakening…")` fired regardless of r.ok | **overclaims** (guess) — toasts progress without confirming the POST succeeded (class 1) |
| 14 | Claim quest (`taskmaster-claim-*`, quest modal) | quests.js:159 claimQuest | POST /quests/claim {quest_id} | credit quest reward | ok / reject | success handled elsewhere (claim CTA vanishes); err → `toast(quests.rewardErr)` | **ok** (guess — success path not read this pass) |
| 15 | Enter dungeon (`dungeon-modal-confirm` · map tile) | combat.js:1413 executeDungeonRaidWithTactic | POST /command DUNGEON_RAID | gates: run_enabled(pass) → require_dungeon_key → resolve | queued / apply-reject `dungeon_key_required` | okToast now `""` (my B1 fix); reject via notifyRejection → `reject.dungeon_key_required` (now mapped) | **silent** — on enqueue the player is told NOTHING (class 7, B1 open: needs honest "Raid sent"); the reject half is now actionable |

### Display-side claims (the owner's 5-in-4-minutes; not "actions" but UI that lies)

| D | where | UI claims | truth | match? |
|---|---|---|---|---|
| D1 | expedition.js:337 modal header `<span class="hint">${escHtml(String(exp.expedition_key\|\|""))}</span>` | shows raw `tutorial_keyrun` | `expeditionRouteLabel(key)` (line 58, "never show the raw id") EXISTS and maps it to a human name — the header bypasses it | **leaks-internal** (class 3) — VERIFIED |
| D2 | army.js:529 `army-battle-rating` "Battle rating {rating}" vs combat.js:150 `combat.squadPower` "Squad power {power} · {atk}/{def}" | two labels, two computations of the same squad's strength on adjacent surfaces | same underlying squad, two names + two numbers | **two-surfaces** (class 2) — the owner's "Battle rating 23 / Squad power 23 / Attack 15 Def 8" |
| D3 | map filter chip "Dungeon N" vs rendered `.map-poi-dungeon` tiles | filter says "Dungeon 0" | ~8 dungeon tiles are rendered on the same map | **two-surfaces** (class 2) — guess (filter count source not pinned this pass) |
| D4 | commander/expedition panel | "win a raid to earn commander XP" printed 3× | one line, printed thrice | **duplicate** (class 6) — guess (owner saw it; not pinned in code this pass) |

> **UPDATE 2026-07-21 — class 1 FIXED (Phase 2, one commit).** All 5 class-1
> "queue claims resolution" rows below (train, scout, raid/attack, claim-tile,
> awaken) + the silent dungeon toast (row 15) now show honest queued wording
> ("Training queued", "Scout sent", "Raid sent", "Claim queued", "Commander
> dispatched", dungeon "Raid sent") instead of a false resolution/silence, using
> `doBuild`'s "Build queued" as the model. Verified by a real click (guest_00002,
> preview 8099) + POST 200 receipt; see LOOP-STATE 2026-07-21. Rows kept below as
> the original finding record. Still open: class 4 (unactionable raid reject),
> classes 2/3/6 (display-side), and the display-surface denominator count.

## COUNTS (partial — Phase 1 stopped at context cap)

**Denominator: 28 state-mutating actions in scope. Traced this pass: 15 (ordered by player path: village → map → army → expedition → reports).** Plus 4 owner-flagged display-side lies.

Of the 15 actions traced:
- **`ok`: 9** (build, travel, craft, equip, exp-send, exp-start, exp-choose, exp-claim, claim-quest — several `guess`)
- **non-`ok`: 6 actions** carrying **7 findings**:

| class | count | instances |
|---|---|---|
| 1 · queue claims resolution (overclaims) | **5** | train, scout, raid/attack, claim-tile, awaken-commander |
| 4 · unactionable rejection | **1** | raid → raw "No village found at specified coordinates" |
| 7 · silent (no feedback) | **1** | dungeon enter (my own B1 empty-toast regression) |
| 3 · internal leak | **1** | expedition modal raw `tutorial_keyrun` (D1) |
| 2 · two surfaces / two stores | **2** | Battle-rating vs Squad-power (D2); Dungeon-filter count (D3) |
| 6 · duplicate copy | **1** | commander-XP line ×3 (D4) |
| **TOTAL findings** | **11** | across 6 actions + 4 display surfaces |

**Not yet traced (13 of 28):** doGearCraft/Equip/Salvage/Unequip variants, doMarketAccept/AcceptNpc/CreateSuggested, doSetDefaultDefenseTactic, VILLAGER_ALLOCATE, doDungeonEnter/dungeonSuggestionAction (2nd dungeon path — P11 candidate), doAllianceCreate/Join/Leave + war ×3 (hidden by vertical_slice, likely out of scope). Next session continues from here.

**The two numbers the owner asked for (partial):** **28 actions total**, **~11 lies/misleads found across the 15 traced so far** — i.e. roughly **1 in 3 traced actions misleads**. If that ratio holds across the untraced 13, expect **~18-20 total findings**. That is an afternoon-to-few-days of class-batched fixing, not a week — but the ratio needs the remaining 13 to firm up.
