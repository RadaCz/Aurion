<!-- MIRROR — auto-copied from .agents/fable/PLAN.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/PLAN.md (gitignored) -->

# PLAN — program backlog (SSOT since 2026-07-12)

> **Covers:** the working backlog derived from the owner's master plan — Current Truth
> snapshot, NOW/NEXT/LATER/PARKED/ARCHIVE items, the "NEEDS DESIGN DECISION" park list,
> and per-program findings (P1–P4). Session log → `STATE.md`; closed decisions → `DECISIONS.md`.

Owner issued a MASTER EXECUTION PLAN on 2026-07-12 → full verbatim text + condensed /goal
version: `MASTER_PLAN.md` (this folder). This file is the working backlog derived from it.
The old D2/D3 vertical-slice plans are preserved below under PARKED — do not resume them
without the A3 gate opening and a fresh code re-audit.

## Current Truth (2026-07-12, Program 0 — one page)

**Verified this session (primary sources, re-derived):**
- `origin/main` == local `main` @ `19d1ba2` — **0 unpushed commits.** All "NEPUSHNUTO/unpushed"
  notes in STATE.md/LOOP-STATE.md older than 2026-07-12 are resolved (owner pushed via
  PUSH.cmd; auto-push is a standing instruction since 2026-07-11).
- **One active game workstream exists:** the running session "AURION production readiness loop"
  (`local_3a480d4f`), working the owner's own /goal "first-15-minutes polish" — which IS
  Program A1 work. It commits + auto-pushes one verified slice at a time (23 commits,
  17 real bugs since loop start per its LOOP-STATE.md; last: `19d1ba2` 2026-07-12 09:36).
- Worktree classification (everything dirty/untracked accounted for):
  - **Foreign in-flight WIP (leave untouched, owner decision):** `tools/studio_n8n_business_loop_gate_v1.py`
    (+8) and `tools/studio_real_n8n_gate_v1.py` (+13) — determinism (sort_keys, sorted listdir)
    + `guard_repo_write` import; uncommitted since 2026-07-10, origin unknown.
  - **Phantom CRLF (leave, don't "fix"):** `game/gear/hero_gear_economy_v1.py`,
    `tests/test_hero_gear_crash_recovery_v1.py` — status-dirty, empty content diff.
  - **Report/gate churn (never stage into product slices):** 8 tracked report json/md files
    (release_candidate, open_beta_browser, play_ui_screenshot, security_abuse, progression×2)
    + untracked `reports/game_loop_gate_720.json` (9/9 PASS artifact, 2026-07-09).
  - **Owner/build artifacts (leave):** `Aurion.zip` (root), `PUSH.cmd`, root chat-summary `.md`,
    `RELEASE/public_demo_latest.zip`, `out/` (tester packet).
- `hero_gear_combat_v1.py` exists in `game/gear/` and is imported by `game/mvp/dungeon_raid.py`
  — parts of the old D2 plan have landed since its baseline; the plan below is stale in
  unknown ways. Re-audit before resuming.
- `.agents/` is gitignored — these continuity files are local-only, no commit needed.

**Reported by the loop session (fresh, NOT re-derived here — single-writer rule; this
session deliberately ran no gates and made no commits while the loop is active):**
- Dev lane after `19d1ba2`: 997 passed / 0 failed. RC gate: `AURION_RELEASE_CANDIDATE_PASS`
  (311 passed, 2026-07-11 closing checkpoint; worktree report diff confirms BLOCKED→PASS).
  Open beta browser gate: PASS. Golden loop gate: 9/9 PASS (2026-07-10).
- First-15-min sweep state: entry funnel + tutorial 1–4 + map first-open done; **remaining:
  reports first-open, full scout→raid→report on a healthy account, mobile pass.**

**Real P0 blocker (unchanged):** first external human playtest. No known technical blocker
to handing the tester packet to one real person (loop verified the packet path 2026-07-11).
The recruiting step is the owner's, not automatable.

**Explicitly NOT being built this month** (master plan + PRODUCT_TRUTH): DAO/P2E/token,
public deploy, Stripe production, Studio feature growth, market/alliance depth, seasons,
new major systems, D2/D3 continuation (parked until A1+A2 gates pass).

## Owner decision queue (2026-07-12 — answer in any order)

1. ~~Early-game tempo~~ — **ANSWERED 2026-07-12 (owner): variant A + villager-floor fix
   approved** ("pokračuj dál varianta A + schvaluju villager-floor fix"). Implemented by
   the master-plan session: `production_engine.compute_production` applies the tick rate
   before the single final floor (+ epsilon guard in `_mul_int_floor` for binary-float
   artifacts); golden baseline_v4 regenerated (determinism proven ×2 byte-identical);
   live proof: fresh village wood/clay/iron/food +3/+3/+2/+8 per tick (was +0/+0/+0/+5).
   Ticker stays 3 s, no other numbers changed.
2. **Portal Phase 8.1 unmake** — approve the fix slice for the 4 portal defects
   (Governance tab, legacy `/game/` entry, proofs links, false "Create account"). The
   current shape is guard-locked (`test_portal_landing_v1.py:33-35`,
   `test_portal_static_pages_smoke_v1.py:60-63`), so pages + guards change together.
   Severity note: `governance/index.html` is a READ-ONLY ops viewer ("Raw ops payload"),
   not a voting UI — exposure is forensic content, not actionable DAO.
3. **Studio worktree residue** — the unused `_repo_artifact_path` helpers (+13 lines,
   foreign WIP since 2026-07-10): finish (wire a real report write) or discard.
4. **Rout tuning** (combat rout factor 120) — feel item, open since 2026-07-09.
5. **Your 3 Internal-Alpha playthroughs** — once the army slice + mobile pass land and
   fresh IAR evidence is assembled (checklist in NOW). Use `docs/10_MIN_PLAYTEST.md`
   (fixed in `75b70c7`) as the walkthrough guide; note anywhere you stall >60 s.

## OWNER DIRECTIVE 2026-07-12 (~13:20) — four programs, re-scoped chapter content

The owner reviewed the game and issued four programs (supersedes the "wait for
3 playthroughs" idle state; the formal IAR playthrough verdict stays open but the
direction is: depth + fixes BEFORE inviting externals):

- **P1 — VILLAGE DEPTH (biggest lever):** missing buildings each with a job —
  Granary (separate food), Marketplace (resource trade — backend exists), Stable
  (cavalry tier), Academy (unlocks), Smithy (unit stat upgrades), Residence
  (population/expansion), Rally point (troop movement). Real level progression
  (meaningful levels, growing cost/time/effect, always-visible "next upgrade + why").
  "Always something to build" recommendation. Where: game/config/buildings +
  village.js + sprites (v720 style) + progression config.
- **P2 — FIX BROKEN:** (a) expeditions cannot be started = BUG — fix send → D&D
  scene → reward; (b) soldier assembly confusion → one clean flow: recruit
  (barracks) → equip gear (forge) → deploy.
- **P3 — DEEPEN IDENTITY:** commander/hero real role + progression + gear loop with
  visible power change (before→after); battle strong PREVIEW + 2 clear tactics
  (+research) + bigger epic deterministic REPLAY as the Travian differentiator.
- **P4 — COHERENCE & PAYOFF:** one primary action per screen; kill ID leaks
  ("Village 001"); rewards must matter (loot "1 of each" makes raids feel pointless).

**Sequencing (session decision, owner may reorder): P2 bugs first → P1 as the main
program → P4 woven in → P3 after.**

### P2.1 expedition investigation results (2026-07-12, live + API evidence)
- Backend chain is FULLY WORKING: EXPEDITION_SEND → travel → EXPEDITION_START
  (IN_PROGRESS, phase NODE) → detail endpoint returns complete D&D scene with
  choices (verified via direct API on a real run).
- **Bug A (FIXED, pending lane):** the hall's "Awaken commander" CTA routed to the
  Army tab, which renders a LOCKED panel with no awaken button when barracks=0 —
  funnel dead end; this alone explains "expeditions cannot be started"
  (HERO_CREATE has no building requirement — tick_runner:2997). Fix: awaken in
  place (`promptAwakenHeroForExpedition` → `doRecruitHero()`), copy updated both
  locales, + silent scene-load failure now toasts (`expedition.sceneLoadErr`).
  5 failing-first tests red→green (`test_expedition_awaken_in_place_v1.py`).
- **Bug B — FIXED (`747a441`):** tick runner paused mid-flow with
  `PermissionError WinError 5` on `os.replace(world.json.tmp → world.json)`
  (reader/writer race on Windows). `write_json_atomic` already retried
  non-truth writes but truth files (world/players/villages.json) took a
  single unretried replace — exactly the writes that matter most were the
  fragile ones. Truth files now share the bounded retry (30 attempts, no
  sleep — spin, per the determinism guard), fail-loud on exhaustion. 3
  failing-first tests + parity contract (14 tests) unchanged; dev lane
  1016/0.
- **Unproven (environment-confounded):** hall panel stale render + scene modal
  not auto-opening after Start — observed only in the degraded automation
  browser (hanging fetches); openActiveExpeditionModal's silent-null path is now
  honest (toast), the rest needs a clean focused-browser session to judge.

### P4 ID leaks — FIXED (2026-07-12, `dece14f`)
Real bug found and fixed (not the literal "Village 001" string, but the same
class): the map/raid target deck showed every rival player's village as the
generic label "Rival village" — the real per-village name (set at
FOUND_VILLAGE, e.g. "guest_00005's Hold") was silently discarded in both
`status_cli.py`'s candidate builder and `target_deck_v1.py`'s label/headline
construction. Battle report headlines had the SAME gap one layer deeper:
`_combat_target_display` resolved NPC camps to their threat name (yesterday's
fix) but returned the RAW village id unchanged for a raid against a real
player ("Victory: v_007 broken"). Both fixed at the source, real name now
wins over the generic placeholder on both surfaces. Dev lane 1023/0.

### P3 identity (presentation only) — 2 of 4 items DONE (2026-07-12, pending commit)
- **Commander readability — DONE.** Hero card was chip soup (Lv/HP/ATK/spell
  all same visual weight). Now follows the SAME "big number + label, then
  breakdown chips" grammar the roster's own `army-total` block already
  established on this exact screen — Level promoted to a 32px headline
  number, HP/ATK/spell demoted to a secondary chip row. Zero data change.
- **Tactics simplified to 2 shown — DONE.** The raid tactic picker rendered
  all 6 attack-tagged tactics as equal cards unconditionally (verified: no
  research-gate exists anywhere in the catalog, confirming the owner's own
  "(další přes research)" is future scope, not built now). Default view now
  shows 2 (AGGRESSIVE_PUSH + STEADY_ADVANCE) + a "Show N more tactics"
  toggle; all 6 remain equally selectable once expanded —
  `attackerTacticsFromPresets` (the actual selectable set) is untouched, only
  the render function's default-visible slice changed. Live-verified: picker
  opens with 2 cards, expand reveals all 6, selecting a hidden tactic then
  re-collapsing keeps that selection visible (never looks like it vanished).
- **Gear before→after — CONFIRMED already wired end to end** (re-checked the
  call chain, not just that the function exists): `gearStashRowEl` — the
  real, rendered row for every item in your gear inventory — appends
  `gearCompareEl(item, equippedBySlot)` directly next to the Equip button
  (`gear_panel.js:241`), and `gearStashRowEl` itself is called from the live
  stash render loop (`:314`) inside `renderHeroGearPanel()`, the exact panel
  wired into the army screen's gear drawer. Every gear item you look at
  already shows a ▲/▼ delta vs. what's equipped before you click Equip. Not
  duplicating it. Flag if you meant a different surface (e.g. a post-equip
  confirmation moment) — the inventory-list delta is the real, live feature
  today.
- **Battle preview — RE-INVESTIGATED properly (2026-07-12), not just a quick
  dismissal this time (own new rule 13: don't trust a fast verdict).** Read
  `battlePreviewVersusHtml` in full: it already shows real numbers, not just
  art — my side's ⚔atk/🛡def/❤hp aggregates, formation blocks, tactic stance
  icon/summary; enemy side's tier + known-unit blocks when scouted (honest
  fog otherwise, `preview-enemy-fog`), plus a risk label and a one-line send
  summary. This is genuinely more than decoration. The one real gap: no
  predicted OUTCOME (win chance / expected losses) — just raw strength
  numbers side by side, player infers the rest. Building that is NOT a small
  presentation task: it would need to either reuse the real `battle_v1.py`
  resolution formula in preview mode (combat-adjacent, needs the same
  authority-map rigor CLAUDE.md requires before touching that file) or
  approximate one (risk of the same "lying number" bug class as yesterday's
  resource-bar fix). Scoped like loot/XP: **needs a proposal + owner
  approval before building**, not blind presentation work. Not written up
  yet — flag if you want it prioritized alongside the other two proposals.

### P4 "one primary CTA, no overlapping panels" — properly re-checked, no new finding
Two things checked, not just spot-checked:
1. `openAttackModal` already dismisses any open tile/game panel before
   opening (modal-stacking guard from an earlier session's "unify screen
   presentation" pass).
2. **Found existing dedicated infrastructure I hadn't confirmed before**:
   `test_single_primary_cta_contract_v706_v1.py` +
   `test_single_primary_cta_v699_v1.py` (6 tests, all green) lock a real
   `flowPrimaryAction()` single-source-of-truth in `shell.js`, consumed by
   both `next_action_chip.js` and `taskmaster_dock.js` — plus explicit
   "no duplicate CTA in idle states" contracts (`build_queue_dock.js` has NO
   `build-queue-cta` when idle; `reports.js`'s empty state doesn't re-wire
   the flow-primary action as a second gold button). This is a real,
   comprehensive, already-enforced system, not a gap.
3. Re-checked my OWN today's commander-card edit specifically for a
   regression (most likely place to introduce a new violation, since it's
   the code I just touched): confirmed CTA-neutral — the awaken CTA still
   only renders inside the `heroIsDormant` branch exactly as before, no new
   button added or removed.
No fresh overlap bug found this pass. Not chased further without a concrete
repro; flag if you hit one live.

### P2.2 soldier-flow confusion — mapped (2026-07-12), NOT fixed, owner input needed
Read the real surfaces (`army.js` roster + `squad_workshop.js`). Finding: the
Army screen already has TWO separate squad-selection UIs stacked on one
screen — (1) top-level roster picker (`SQUAD_UNITS` +/- controls, its own
"go to map" CTA, feeds raid target selection) and (2) inside a collapsed
"🛠️ Armory" drawer, Squad Workshop's OWN squad row (`squadWsSquadRow`) with
its OWN CTA (equip gear / "go to battle"). A prior session already tried to
soften this ("Barracks = base units, Forge = gear units" framing hint exists
in squad_workshop.js:377-382) but the duplication itself — two squad pickers,
two CTAs, unclear which one a raid actually uses — is still there and is
almost certainly the "naráz" (all-at-once) confusion the owner named.
**Why not fixed in this pass:** this is Army screen layout/IA, "feel"-adjacent
per CLAUDE.md rule 10 (needs the owner's eyes, no test coverage anchors
"correct" behavior here), and the two pickers may serve genuinely different
purposes (raid squad vs. gear-equip squad) that a rushed merge could break
rather than clarify. Needs a proposal reviewed before touching, not a blind
diff.

### P1 building-catalog truth audit (done 2026-07-12, read-only) — PARKED per owner
Owner directive 2026-07-12 (~13:50): stop presenting engine/balance forks —
those are conscious design decisions for later, made all at once. Park them
here; do not implement, do not re-raise one at a time. Canonical catalog =
`game/content/villages/buildings_v1.json` (16 buildings, guard-locked).

## NEEDS DESIGN DECISION — village depth (park here, decide together later)

| # | Building | What's actually true (re-derived, not guessed) | My recommendation |
|---|---|---|---|
| 1 | **Granary** | `production_engine`'s cap formula is UI-preview-only; the REAL per-tick cap is a separate, older `tick_runner._village_food_cap` whose granary bonus is gated behind `world.params.buildings_d_enabled` (default False, no config flips it). No UI even shows a separate food cap today (resource bar's single `resource_cap` is warehouse-only, applied to all 4 resources). Buildable-but-inert until decided. | Flip the Sprint-D gate on (simplest, existing formula, no new code) + add a food-cap display line — over rewriting the capping formula, which touches more surface for the same outcome. |
| 2 | **Market** | Backend (`market.py`) fully works and is UNGATED today — always-on nav tab from tick 0, no building check anywhere in the 3 call sites. Adding a building gate REMOVES existing free-trade, not adds a feature. | Don't gate it. A `market` building could instead grant a bonus (lower fee%, higher offer cap) rather than a hard lock — avoids taking capability away from anyone already relying on it. |
| 3 | **Stable / cavalry** | `light_cav_t1` is a pure content stub — zero references in tick_runner/battle_v1/unit_economy/service.py. Not trainable, not costed, no combat-tag handling. A real Stable = new unit-tier engine wiring (train gate + cost + battle_v1 resolution), the single most combat-code-adjacent item on this list. | Treat as its own program, not a P1 slice — needs an authority map (à la the old D1A gear maps in DECISIONS.md) before any code. Lowest priority of the four. |
| 4 | **Residence** (2nd-village founding) | Confirmed nothing exists — only `RESETTLE_VILLAGE` (reclaiming conquered ruins) is in the engine. No settle/population-growth mechanic at all. | Full design-from-scratch; likely belongs in A4 (social/expansion) more than A3 depth — flag for that conversation too. |
| 5 | **Rally point** | Zero backend reference; the existing "rally strip" UI already shows march/travel data without any building. Building it means deciding what it actually DOES beyond the current strip. | Cheapest of the four IF the answer is "cosmetic identity only, strip stays functionally the same" — otherwise it's a new mechanic and belongs with Residence. |
| — | **Academy / Smithy naming** | `research_lab`+`library` likely already cover Academy's job; `armory` (empty effects) is the natural Smithy slot. Catalog also carries BOTH `forge` and `workshop` despite the v710 "one name" decision — needs untangling regardless of Academy/Smithy naming. | Not urgent — surfacing/renaming decisions, not new-content blockers. Bundle into whichever slice touches the interior ring next. |

General finding (still true): the catalog's `effects` column is dead (empty
dicts) — real effects are hardcoded in engine formulas. "Always visible next
upgrade + why it pays" needs a projection surface regardless of which
buildings get picked — worth building once, ahead of picking #1-5 above.

**Status: parked, not blocking anything else. Loop continues on P2/P3/P4
achievable work below without waiting on this list.**

## CONTINUOUS WORK BRIEF 2026-07-12 (~15:00-20:00) — Část 1+2 DONE, stopped per instruction

All 7 approved items landed and pushed, in order:

**Část 1 (owner pre-approved):**
- `398d653` game(economy) — raid loot_percent 30bp→80bp (battle_v1.py hardcoded
  default, confirmed live authority); new `raid_win_hero_xp_v1.py` = flat +5
  commander XP on every raid win (not just first-blood, not flag-gated) —
  fulfills an EXISTING frontend promise (army.js heroProgressHintHtml already
  waited on hero.xp>0). Live-verified via the real production call site: loot
  28 (was 8), hero xp 0→5.
- `e809a53` ui(army) — squad-flow contextual CTA (approved proposal A+B):
  roster CTA reads squadWsProjection() (no new state) — equipped→dominant
  "Raid with your squad", equippable-not-equipped→nudge+secondary, neither→
  unchanged. squadWsSquadRow got an "Equipped units" heading (kills the
  "squad" word collision).

**Část 2 (dosažitelná soudržnost, bez balance/owner rozhodnutí):**
- `ec8f166` fix(combat) — post-combat toast had `pointer-events:none` on its
  own Claim-reward/View-report buttons (live-confirmed unclickable for the
  whole 4.8-6.2s lifetime) + it lingered visibly behind the replay modal;
  both fixed (z-index stacking itself was already correct, not the bug).
- `4a41fd7` ui(army,expedition) — dead empty space: expedition hall's 72px
  decorative dark banner removed entirely; hero gear's 3 empty slot cards
  (fresh-player default state) collapse to one compact chip row, full cards
  return the moment anything is equipped.
- `9e5eb72` fix(village) — "Builders idle" flicker root-caused precisely: a
  fast build (1-2 ticks) never populates queues.build, so once the optimistic
  pending-order entry's grace window expires, the idle alert flashes right
  after a SUCCESSFUL build. Fixed by also checking a recent BUILD_FINISHED
  feed item (reuses existing player_feed, no new state).
- `bb0e645` fix(combat) — openDungeonRaidModal was missing the same
  map-bottom-sheet-dismiss fix openAttackModal got on 2026-07-07 ("tile
  detail pod raid modalem" — the dungeon-raid variant specifically).
- **One-primary-CTA spot-check:** attack modal (clean, 1 gold), expedition
  hall (clean, 1 gold Send + non-gold selectable offer cards), army roster
  (fixed via squad-flow work above). No further competing-CTA screens found
  in the screens checked.
- **Expedition hall readability:** already correct on inspection — the
  "selected expedition + Send primary, rest secondary" structure the owner
  asked for already exists in `expeditionHallBodyHtml` (one gold CTA per
  state, offer cards are non-gold selectable divs). No change needed beyond
  the banner removal above.

**Every commit:** failing-first tests, targeted + broader regression run,
manifest regenerated, live DOM/function verification (screenshots blocked
by a `computer`-tool-specific timeout this session — disclosed per commit,
DOM/console evidence substituted). No full pytest re-run per item after the
first one (owner instruction: no re-run ceremony); one full pytest -n auto
did run early in this session and surfaced+resolved a real process-discipline
lesson (own concurrent preview server flaked 10 unrelated tests — verified
in isolation, not assumed).

**Deliberately NOT touched (per explicit instruction):** village-depth
(sýpka/tržiště/stáj/rezidence/rally — still needs your design pass, see
NEEDS DESIGN DECISION below), battle-preview outcome prediction (not asked
for this pass — battle preview already has real fog-honest tactic-reactive
two-sided display, per `test_army_command_screen_v1.py`; a *predicted
outcome* number would be new scope, flagging for your call if that's what
you meant), owner-gated systems (alliance/market writes/PvP/DAO/deploy),
balance beyond the two approved numbers.

## FINDING for owner attention 2026-07-12 — rate limiter exists but is NEVER wired in

`clients/game_api/service_layers/ops_policy.py` has a real `RateLimiter` class
(sliding window, monotonic clock, per-key buckets, workdir-scoped opt-in via
`ops/policy.json`'s `rate_limit.enabled`/`per_minute`). `service.py:2542`
instantiates it (`_RATE_LIMITER = RateLimiter()`) — but grepped the entire
codebase and **`.allow()` is never called anywhere**. The class's own logic
is now tested and correct (`tests/test_ops_rate_limiter_v1.py`, 6 passed,
written today since zero coverage existed before), but nothing in the live
request path actually consults it — a malicious or buggy client can hit
any endpoint at unlimited rate today.

Did NOT wire this into the dispatch path myself: doing so touches the
shared `service.py` request-handling flow (a "tangled chokepoint" by
CLAUDE.md's own description) and requires real decisions I don't have —
which endpoints, what per-minute threshold, workdir-level policy file
provisioning — none of which are mine to pick unilaterally. This matters
most once A2 (external playtesters) starts; recommend deciding before
then, not urgently before that.

### NOW — Program A1 (executor: "AURION production readiness loop" session)
1. Finish the first-15-min polish sweep (owner's /goal). Done by 2026-07-12 midday:
   reports empty-state, scout→raid→report walk on a healthy world (clean), economy
   death-spiral removed (upkeep ratchet bounded — owner-approved, `e8f5323`). In flight:
   army/train screen detail (`army.js` + `test_army_unlock_card_honest_v1`). Outstanding:
   **mobile pass on the main path**; tempo decision (owner queue #1) feeds first-15-min feel.
2. Then assemble the **Internal Alpha Ready** evidence — concrete slots, each needs a
   FRESH artifact dated after the last A1 code commit (`e0a8d4f`):
   - [x] dev lane green — **1008 passed / 3 expected skips / 0 failed** (227 files,
         2026-07-12, run on the exact committed tree)
   - [x] golden determinism ×2 — baseline_v4 generated twice, full-dict identical,
         golden test green (2026-07-12)
   - [x] release candidate PASS — **AURION_RELEASE_CANDIDATE_PASS** (311 passed,
         3m08s, 2026-07-12 12:49, on `e0a8d4f`)
   - [x] browser/DOM loop PASS — **OPEN_BETA_BROWSER_PASS** (automated full
         playthrough, 12:50) + **GAME_LOOP_GATE_PASS 9/9 ×2 identical** (12:51);
         evidence committed as `b1f4162`
   - [~] live DOM walkthrough — covered piecewise on 2026-07-12: entry/founding, first
         build with honest queued feedback, army locked/unlocked states, resource-bar
         truth (+3/+3/+2/+8), map first-open + mission banner (loop, desktop), full
         scout→raid→report walk (loop, desktop, clean). The open_beta gate provides the
         consolidated automated pass.
   - [x] mobile viewport 390×844 — **PASS, gap closed 2026-07-12 ~13:15**: all 4 main
         tabs zero horizontal overflow, bottom nav fits, primary CTA visible/tappable,
         real build action works with honest feedback, console clean, AND map content
         verified on a fresh workdir (5 SVGs, 386 px map scene, filter chips, mission
         banner showing the no-scouts honesty copy live, zero overflow, zero console
         errors). The earlier failure was the aged workdir + degraded browser pane,
         both replaced.
   - [x] fresh launch lands on play.html — `AURION.cmd` → `AURION_START.cmd` →
         play_launcher; every boot today landed on play.html directly
   - [ ] no open P0 / shameful screen — one transient nit found (below), owner judges
   **Findings from the mobile/live pass (2026-07-12):**
   - NIT — **DOWNGRADED to low confidence (2026-07-12 ~13:05)**: the "idle claims
     visible during an active build" observation could not be reproduced under
     instrumentation, and the measurement environment turned out to throttle both the
     sampler AND the client's own status polling (background-tab timer throttling in
     the automation browser — 7 of 40 samples fired, client tick lagged 9+ ticks).
     The original observation happened in the same throttled environment, so the
     "flicker" is plausibly an artifact of delayed polling that a real focused browser
     window never exhibits (both build paths verifiably register pending orders —
     `app.js:149`, `village.js:1310`). DO NOT code a fix on this evidence. Re-judge
     during the owner's focused-browser playthroughs; if panels visibly deny a running
     build for >2 s there, rerun the sampler in a FOCUSED window before touching
     `pending_orders.js`.
   - LEAD (low confidence, likely automation artifact): server log showed two guest ids
     polling concurrently during one visible tab session. This session juggled 2 servers
     + several storage-cleared reloads, so double-founding cannot be separated from the
     environment; if a future clean session sees two pollers from one fresh tab, treat
     as a real double-founding race.
3. **Owner step:** 3 separate owner playthroughs → his verdict "hra má hlavu a patu".
   Prepare a 1-paragraph "what to do, what to note" brief for him (reuse
   `docs/10_MIN_PLAYTEST.md`, no new doc).

### NEXT — gated only on NOW
- A2 external validation: 3 quiet playtests, agent fixes hard-blockers only, log the rest.
- B1 portal truth slice — audited read-only 2026-07-12; four concrete defects to fix
  BEFORE any external person can reach the root URL (A2 precondition, NOT an A1 blocker —
  `play.html` + game `js/` verified clean of these links). **OWNER-GATED: the current
  portal shape is guard-locked** — `test_portal_landing_v1.py:33-35` requires the
  `/status/proofs.html` link + `portal-proofs-link` testid, and
  `test_portal_static_pages_smoke_v1.py:60-63` requires `/governance/` and `/game/`
  links in the portal body ("Portal Phase 8.1" decision). Those recorded decisions
  directly conflict with the newer master plan (stop-rule 9: no player-visible DAO;
  Gate B: one entry) and PRODUCT_TRUTH (no proof surfaces for players). Per escalation
  rules this session does NOT resolve the conflict; the owner unmakes Phase 8.1, then
  the fix slice updates BOTH the pages and those guard assertions together:
  1. `aurion_web/index.html:18` Governance tab in main nav + `:141` DAO claim —
     violates master-plan stop-rule 9 + PRODUCT_TRUTH (DAO must not be player-visible).
  2. `index.html:74` second game entry `/game/?autostart=1` → legacy twin client —
     exactly the "two incompatible entries" Gate B forbids (canonical = `/play.html` only).
  3. `index.html:100,124` links to `/status/proofs.html` — proof/forensic surfaces are
     banned from player-facing copy (PRODUCT_TRUTH: no proof dashboards for players).
  4. `onboard.html:32-41` "Create account" form — VERIFIED false promise
     (`js/onboard_portal.js:17`): the email is stored only in the visitor's own
     localStorage (`aurion.account.pending`) and never leaves the browser, then a
     "coming soon" toast shows. Nothing is created, nobody can be contacted. Fix in the
     B1 slice: honest label ("Notify me later — coming soon") or remove the form until
     B2 shared identity exists. Guest path (`Continue as guest` → `/play.html?onboard=1`)
     is honest and stays.
- D1 ops minimum as needed for handing builds to testers (backup/push discipline mostly done).

### LATER — valid but locked
- A3 depth chapter as ONE chain: D1 reward source → D2 hero gear loop → D3 squad gear →
  research multiplier. Gate: A2 passed.
- A4 social: defense/fair conflict → market → alliance → season. Gate: A3.
- A5 closed alpha → public beta → live (owner-gated). B2 shared identity. C Studio
  production readiness + first customer (C4 = owner outreach). D2 release rhythm,
  D3 legacy/gate-sprawl cuts. E DAO/P2E R&D last.
- D1 ops inventory (read-only audit 2026-07-12): EXISTS — `tools/backup_workdir.py` +
  `online_backup_restore_smoke_v1.py` + world/gold snapshot exports,
  `docs/ops/LIVE_BETA_OPS.md` runbook stub (launch env, world_scale, rate hygiene,
  observability), separated runtime workroot, ops API-key gating. MISSING for closed
  alpha — off-site backup schedule (execution owner-gated), rollback procedure on a
  versioned release, incident runbook, verified rate-limit enforcement. No action until
  the A5 gate approaches.

### PARKED — in-flight, must not silently resume
- **D2 Hero Gear remainder** (plan below): partially landed since baseline e194424
  (combat hook exists + wired; crash-recovery test exists; squad workshop UI shipped
  `71d9d9f`). Resume = A3.2 gate + fresh authority re-audit against code first.
- **D3 Squad Gear** (plan below): starts only after D2 done, per master plan A3.3.
- **Studio n8n gate diffs** — RESOLVED 2026-07-12: determinism half committed as
  `9431d7a` `studio(gates): deterministic request bodies + stable action lookup`
  (pushed; staging proof in WORKLOG.md). Remaining worktree residue = the two unused
  `_repo_artifact_path` helpers + `guard_repo_write` imports (+13 lines, foreign WIP
  since 2026-07-10) — owner decides: finish (wire a real repo-local report write) or
  discard. Discarding foreign hunks stays owner-gated.
- **Rout tuning** (combat rout factor 120): owner-gated feel item, untouched.

### ARCHIVE — historical, not product truth
- STATE.md "Priority next session" list (verified stale 2026-07-11 — items 1–2 already shipped).
- `UX_BACKLOG.md` / `VISION_LEDGER.md` claims unless re-verified against code.
- `EXEC_ROADMAP.md` (2026-07-06) remains strategic context (distribution bottleneck still
  true), but MASTER_PLAN.md (2026-07-12) supersedes its execution ordering.

---

# PARKED detail — D3 SQUAD GEAR VERTICAL SLICE (frozen 2026-07-12)

> Baseline e194424 is long superseded; several steps may have landed via other commits
> (e.g. squad_workshop.js). Re-audit before trusting any row.

| phase | status |
|-------|--------|
| A discovery -> .agents/fable/D3_DISCOVERY.md | done |
| B squad_gear_projection_v1 + authority tests (10) | frozen |
| C squad_combat_v1 shared truth + battle_v1 delegation + report squad block + parity tests | frozen |
| D Army UI squad workshop (delegated handlers, i18n en/cs, 3 viewports) | frozen (partially shipped via 71d9d9f?) |
| E tools/d3_squad_gear_gate_v1.py + vertical-slice test | frozen |
| F browser gate reports/d3_squad_gear/ (3 viewports) | frozen |
| G focused suites + D1/D2 gates re-run | frozen |
| H independent diff review; fix P0/P1 | frozen |

Constraints (still binding on resume): no unit_weapon revival, no unequip command, salvage
stays forbidden, no villager decrement change, dungeon-only combat path, index-aware staging.

# PARKED detail — D2 HERO GEAR PLAYER LOOP (frozen 2026-07-12)

> Same warning: baseline e194424 superseded. Known-landed since: `hero_gear_combat_v1.py`
> exists and is imported by `dungeon_raid.py`; `test_hero_gear_crash_recovery_v1.py` exists
> (tracked); gear_panel/salvage/craft surfaces shipped in earlier waves. The step table
> below reflects 2026-07-09 knowledge, not current code.

Mission: full visible gear loop (dungeon drop → Army UI → compare → equip → stronger dungeon
battle → report line → unequip parity → salvage once → shards → craft once → equip).

Architecture (DECISIONS.md D2): canonical HERO_GEAR authority = `inventory.json` items +
`equipped_by_player` via `hero_gear_state_v1.py`; legacy alpha `heroes.json` = adapter only;
shards/receipts in `heroes.json` (tx maps); combat via `hero_gear_combat_v1.py` →
dungeon `player_damage_multiplier` (int milli); projection via `hero_gear_projection_v1.py`.

| step | status (as of 2026-07-09) |
|------|--------|
| S1 equip authority + migration + readers | done (`test_hero_gear_authority_v1.py`) |
| S2 combat hook + report + parity tests | partial — need cap, fail-closed affix, byte replay |
| S3 single salvage authority + crash recovery | was active |
| S4 projection completeness + player scope | was active |
| S5 UI safe DOM + confirm + i18n + polish | was active |
| S6 browser gate 3 viewports + interaction matrix | pending |
| S7 backend test matrix (XSS, dual-store, crash, combat) | was active |
| S8 fresh-context reviewer; P0/P1 loop | pending |
| S9 filtered commits | superseded — check git log for what landed |
