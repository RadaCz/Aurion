# Phase 5 — First Conflict Loop (WORKING)

_Goal: the player must be able to run a closed strategic loop —
**scout → read intel → compose army → send march → combat → report → loot/losses → claim
territory → enemy retaliation → defend/recover** — using the EXISTING deterministic core and
command pipeline. No new meta system (no DAO/P2E/crafting/hero gear). Do not rewrite
`tick_runner.py` / `service.py` without a stated necessity (each such necessity is recorded below)._

## Inventory — what already exists in core

| Mechanic | Core file(s) | API | UI | End‑to‑end? | Gap | Proposed fix |
|---|---|---|---|---|---|---|
| Scout + intel | `game/mvp/scout_intel_v1.py`, `intel.py` | `POST /api/game/quick/scout` (→ `SCOUT_SEND`); feed `SCOUT_RESULT` w/ `intel{risk,recommended_troops,possible_loot,target_flavor}` | map tile → scout; report card (Phase 4) | **Yes** | Map tile detail shows flavor but not always defense/expected‑loot/travel/recommended‑force in one glance; exact numbers can show pre‑scout | **C1**: tile detail = defense estimate + expected loot + travel + risk + recommended force; hide exact data until scouted |
| Army / training | `game/mvp/unit_economy.py` (`TRAIN`) | `POST /api/game/quick/train?unit=&n=` | `army.js` (militia/archer +1/+5) | **Yes** | Training works but there is no **pre‑attack composition** step (choose counts, see attack/capacity/travel/risk) before sending | **C2**: army‑composition picker feeding the raid (client shows attack/capacity/travel/risk; server authoritative) |
| Travel / marches | `game/mvp/travel_time.py`; world `travels[]` | `TRAVEL_START`; `activeTravels()` | map march overlay + chips | **Yes** | Marches render; need to confirm sent units leave available pool and no double‑submit | **C3**: verify pool decrement + march ETA + idempotent submit (client disables CTA on send; server dedups by `client_request_id`) |
| Raid / combat / losses | `game/mvp/battle_v1.py` (deterministic, no RNG), `pvp_raid_mvp_v1.py`, `raids.py`, `combat_mvp.py` | `POST /api/game/quick/raid` / `attack_npc` (→ `ATTACK`) | quick raid + battle report + replay | **Yes** | Combat is deterministic and produces victory/defeat/partial losses already | **C4**: verify win/lose/partial reachable by composition; expose result via Phase‑4 report (done) |
| Economy: production + storage | `production_engine.py`, `economy_costs.py`, storage caps | tick loop; `status` resources | HUD pills | **Yes** | Loot credited to resources; must confirm storage capacity is respected and losses truly removed | **C5**: verify loot respects capacity + lost units removed; report equals state |
| Territory claim | `tick_runner.py` `CLAIM_TILE` (adjacency + `tile_taken` guard), `CAPTURE_TILE`, `claim_suggestion_v1.py`, `region_control.py` | `POST /api/game/command {type:CLAIM_TILE}` | `doClaimTile()` + map `claimable` badge | **Partial** | Claim requires only *adjacency* + not‑taken; **no resource/unit cost**; map ownership refresh needs confirming | **C6**: add a claim cost/unit condition; ensure map + economy visibly change on claim |
| Threat | `tick_runner.py` `world.threat.by_player`; `PATROL` reduces (−15, costs 10 food) | **`POST /api/game/command {type:PATROL}`** (generic pipeline, origin‑guarded) — already used by the old web UI | old web UI only | **Partial** | Threat counter exists and PATROL lowers it via the generic command route (no new route needed), but **nothing raises threat on raid/claim** | **C7**: raise threat on aggression; **C8**: reuse the existing `PATROL` command in `aurion_web` (do NOT add a quick route) |
| Retaliation / incoming | `retention_hooks_v1.py` derives `raid_incoming/march_incoming` from inbound `travels[]`; `sieges.py` | — | map/report "incoming" hints (data‑driven) | **No** | Incoming detection exists, but **no producer** schedules an enemy march against the player, so retaliation never actually arrives | **C7**: on threat threshold, deterministically schedule an NPC retaliation march (inbound travel w/ ETA) the player can see in advance |
| Defense decision | `tick_runner.py` `PATROL` (threat), wall/building levels, `TRAIN` (defenders) | `PATROL` via generic `/api/game/command`; `TRAIN` via quick | army/village | **Partial** | Commands exist; no explicit pre‑retaliation choice surface in `aurion_web` | **C8**: defense surface (Patrol / Fortify / Train defenders) reusing existing commands before ETA |
| Reports next action | `player_feed_v1.py` `next_action`; Phase‑4 `reportViewModel` | in `status.player_feed` | Phase‑4 result card (one gold CTA) | **Yes** | Per‑report next_action exists; needs the C10 context mapping to be complete for defend/incoming/claim states | **C10**: ensure every report kind maps to exactly one contextual CTA |
| Quest / player_flow | `player_flow_v1.py`, `questline_v1.py`, `quests_v1.py` | `status.player_flow`; `/quests/claim` | taskmaster/quests | **Yes** | Drives the onboarding to barracks→militia→scout→raid | Reuse as the loop spine; do not fork |
| Recovery / protection | `newbie_protection` (reject reason), `protection_ticks` (world_config) | — | — | **Partial** | Protection concept exists; no explicit post‑defeat recovery action or anti‑repeat‑attack window surfaced | **C9**: post‑defeat recovery CTA + short protection window + reachable army rebuild |

## Wire‑vs‑build summary
- **Already wired (verify + light UI only):** C1 (scout intel), C2 (train), C3 (march), C4 (combat), C5 (economy), C6 (claim command — needs cost), C10 (next_action).
- **Genuinely missing (new, deterministic, in core command pipeline):**
  - **C7** threat‑on‑aggression + scheduled NPC retaliation march with visible ETA — new module
    `game/mvp/threat_retaliation_v1.py` (pure fns), tick_runner calls it (integration only).
  - **C8** defense decision **surface** in `aurion_web` reusing the existing `PATROL` command
    (via generic `/api/game/command`) + `TRAIN`/build — no new route.
  - **C9** post‑defeat recovery CTA + anti‑repeat protection window (server‑evidenced).

## Constraints honored
- No DAO/P2E/crafting/hero‑gear/new meta.
- Reuse existing commands (`SCOUT_SEND`, `TRAIN`, `TRAVEL_START`, `ATTACK`, `CLAIM_TILE`, `PATROL`).
- Stated `tick_runner` necessity (C7): retaliation needs a deterministic per‑tick producer — the
  only place enemy marches can be scheduled against a player is the tick loop. Any edit is additive
  and baseline‑safe (only materializes on the aggression path), mirroring the existing conquest‑stats guard.
- No fake UI success; server remains authority; internal codes only in the technical Proof; one dominant CTA per screen.

## New playthrough gate (planned)
`--conflict-audit` (extends `tools/open_beta_browser_gate_v1.py`): a fresh player runs
spawn → build barracks → train militia → scout → raid → march completes → open report → claim tile →
retaliation appears → prepare defense. After **each** step the gate asserts the real **backend state**
(not just DOM): units debited/credited, resources + storage, active march, combat losses, tile owner,
threat, retaliation ETA, report + next_action. Verdict `CONFLICT_LOOP_AUDIT_PASS/FAIL`.

## C7 — schema compatibility study (before implementation)

| Concern | Finding |
|---|---|
| `world.travels` shape | **Not a stored array** — `status_cli` *derives* it each call from pending `*_RESOLVE` events in `events.jsonl` (`BATTLE_RESOLVE/RAID_RESOLVE/SCOUT_RESOLVE/EXPEDITION_RESOLVE`) where the player is attacker **or** defender and `execute_tick > tick`. Fields: `schema, phase, event_id, type, execute_tick, sent_tick, from_x/y, to_x/y, total_ticks, attacker_id, defender_id, mission, troop_hint`. |
| Completion logic | Player `ATTACK` emits a future `BATTLE_RESOLVE` event; the tick loop's cursor-based due-event applier (`etype=="BATTLE_RESOLVE"`) calls `_resolve_battle(...)` which **hard-indexes `villages["villages"][src]`** for the attacker village → **KeyError for an NPC attacker with no village**. So a raw `BATTLE_RESOLVE` is **NOT safe** for NPC inbound. |
| `retention_hooks_v1` | Reads the derived `travels[]`; classifies `type` containing `RAID`/`BATTLE` as `raid_incoming` with `ticks_remaining`. A retaliation travel of type `RETALIATION_RESOLVE` would fall through to `march_incoming` unless the keep-list + classifier include it. |
| `resolve_battle_v1` | Takes **attacker troops from the command payload** (`payload.troops`) and tolerates a missing attacker village (`villages.get(src, {})`). So an NPC attacker can be **synthesized** (troops in payload, `from` = synthetic id) and resolved by the **real** resolver — no NPC village required. |
| Threat state | `world.threat.by_player[pid]` (int), reduced by `PATROL`; nothing raises it. `/api/game/threat` derives level/ETA only. |

**Decision (smallest backward-compatible change, no second march system):**
- Store the retaliation plan in **`world.retaliation`** (`{active:{pid:plan}, cooldown_until:{pid:tick}, applied_events:[...]}`) — real backend state, exactly-once by event_id.
- Resolve due retaliations by calling **`resolve_battle_v1` directly** (synthesized NPC attacker via payload troops vs the player village), NOT via the village-coupled `_resolve_battle` wrapper → avoids the KeyError and honors "use the existing resolver".
- **Display**: project `world.retaliation.active` into the derived `travels[]` in `status_cli` as a `travel_v1` item (`type:"RETALIATION_RESOLVE", mission:"retaliation"`), and teach `retention_hooks_v1` to classify `RETALIATION` as `raid_incoming`. This reuses the existing incoming/march UI — one tiny keep-list/classifier extension, not a parallel pochod system.
- `tick_runner.py` gains only **integration calls** into `game/mvp/threat_retaliation_v1.py` (record aggression on applied raid/claim; per-tick schedule + resolve).

## Defaults (in `world.params.retaliation`, overridable; gate must NOT set threat directly)
`threat_gain_raid=35, threat_gain_claim=25, retaliation_threshold=60, warning_ticks=8, travel_ticks=6,
cooldown_ticks=40, max_active=1`. First closed tutorial loop (1 raid + 1 claim = 60) reaches the
first weak, survivable retaliation naturally.

## Status (C7.2)
- **C1–C5, C10** — wired (verified by the conflict audit end-to-end).
- **C6.1** — **DONE**: map ownership projection (`owner_id`/`owned_by_current_player`/`claimable`) + UI + API‑verified audit.
- **C7 / C7.1 / C7.2** — **DONE**: threat rises only on applied aggression (idempotent by event id);
  the event queue is the sole scheduler + resolver (`RETALIATION_RESOLVE`, `execute_tick =
  created + warning + travel`); one shared authoritative projection (`load_pending`, queue → validated
  mirror) feeds tick scheduling + `status.travels` + `/api/game/threat`; per‑player cap from the queue;
  atomic bookkeeping (bookkeeping fault → tick aborts before persist, retry applies exactly once,
  stable `battle_<event_id>` report/replay); scheduling failures leave a durable
  `RETALIATION_SCHEDULE_ERROR` event; NPC retaliation goes through the SAME `_resolve_battle`
  lifecycle (synthetic attacker, standard report/replay/stats); localized `RETALIATION_RESULT` feed
  card (EN default + real EN|CS topbar switcher, `?lang`/localStorage persistence).
- **C8 (defense decision)** — **OPEN** (not started).
- **C9 (recovery)** — **OPEN** (not started).

### Known performance debt (post‑alpha, do NOT refactor now)
`load_pending` / `pending_from_events` read the whole `events.jsonl` (O(n)) on each tick‑scheduling
decision, `status.travels` build and `/api/game/threat` call. Fine at alpha scale; index or tail‑scan
later if the log grows large. Tracked as post‑alpha debt.

_Phase 5 uncommitted until the C6+C7 narrow commit._
