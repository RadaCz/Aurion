# NEXT — direction from the owner's CEO seat

> Standing brief, OVERWRITTEN each round. History lives in `LOOP-STATE.md` / `WORKLOG.md`.
> **Session start:** read `LOOP-STATE.md`, `PROGRESSION_INTEGRITY.md`, then this file.
> **Session end:** write results into `LOOP-STATE.md`, not into this file.

_Round written: 2026-07-21 (fifth revision). Supersedes everything above it._

---

## Standing rules for every report

**Verdicts are three words: `verified` / `partial` / `failed`.** Never prose.
**Degradation rule:** if the reproduction the verdict rests on was not actually performed,
the result is `partial`. Render function instead of click → `partial`. Client toast
instead of server result → `partial`.
**Roles do not mix.** Diagnosis is read-only. Editing belongs only to a fix step.
**Label the bins:** `verified` / `inferred` / `guess`, and the label survives into the report.
**Show pictures on any UI change** — before/after, desktop 1280x800 + mobile 390x844,
`reports/ui_review/<slice>/`. Region zoom when a full-page capture times out.

---

## The owner ran the FULL suite. Read this before anything else.

`pytest -n auto` → **10 failed, 4155 passed, 8 skipped, out of 4173.**

The dev lane runs **1229**. The full suite is **4173**. Roughly **2900 tests never run in
the lane** — and sitting among them, red, are the tests that encode the owner's actual
complaints:

- the full expedition chain by clicks
- the tutorial dungeon-key grant
- `test_r15b`, whose own docstring reads *"Owner-reported symptom: výběr tile na mapě
  neotevře akce"*
- the std.2 contract test for silently dropped clicks

**"Dev lane green" has been reported for days while these were red.** That is the reason
the game keeps not working despite everything being green. Do not report a lane verdict
again without stating which suite it covers.

---

## THIS ROUND — in this order

### 0.0 THE CHAIN WORKS — and the owner's walk exposed two new player-visible defects

**Good news first, and it is real:** the owner completed the tutorial expedition in a real
browser and now holds **"Dungeon keys held: 2"**. That is the first time in this project's
history that a human, from the player's seat, has walked expedition → reward to completion.
The first leg of article 7 is proven at the boundary that counts. Not a harness.

Two defects fell out of that same walk. Both are player-visible. Both jump the queue.

#### (a) The key counter does not distinguish tier — and the keys are probably unusable

He holds 2 keys as **Commander L1**. You established today that `tutorial_keyrun` grants
`key/dungeon_t2` (explicit grant plus the `tier_1` drop-table roll), and that t2 is gated
behind hero level >= 2 or equipment. So he is very likely holding **two keys he cannot
use**, while the UI tells him only "Dungeon keys held: 2".

This is the literal source of his oldest complaint — *"I have a key and the dungeon does
nothing"*. Verify the tier he actually holds, then fix the surface: **the count must say
what it is** (tier, and whether it is usable at his current level), not a bare number that
implies entry. If the honest answer is "you hold 2 tier-2 keys and need hero level 2",
say that.

Note this changes the reading of your item-1 work: fixing the test made the **t1 path**
correct in the harness, but a live player walking the tutorial still ends up with t2.
Determine whether the onboarding `step_first_expedition` t1 grant fires on the real path,
or whether the live player only ever receives t2.

#### (b) The tick has degraded 4x with world age — this is the real "nothing happens"

Measured from the owner's own screenshots, same world, same day:

| tick | interval shown |
|---|---|
| 3343 (morning) | `next in ~6s`, then ~5s, ~2s |
| 6715 (evening) | **`next in ~23s`**, then ~19s |

**Six seconds to twenty-three, over 3300 ticks of ageing.** At 23s per tick the game is not
playable — every action takes half a minute to resolve, and that is the "I click and nothing
happens" feeling more than any toast ever was.

There is precedent: an earlier stall on this project was **not in the tick loop** but in a
read-storm over 25k reports plus an unbounded directory; both were bounded. Something is
growing again, possibly by a different route.

**Measure before touching anything.** Profile a single tick on the live :8080 world and say
where the time goes. Compare against a fresh world at the same code. Report the growth
curve — is it linear in world age, in report count, in something else? Then propose.
**Do not restructure the tick loop.** Nothing moves to another drive; the earlier fix was
bounding what grows, not relocating it.

---

### 0.0001 THE SURFACING BLOCK — this is the round. Ship it. Stop diagnosing.

Your re-raid finding is accepted: three fresh-world reproductions plus a monkeypatch
proving `_consume_dungeon_key` was never called. **The server is correct and exactly-once
holds.** Owning that your earlier "edge bug" was your own contaminated trace is exactly
right, and it closes the last server question.

That means **everything left is client-side and every bit of it is visible.** Five premises
have now been disproved by measurement in two days — four of them mine. The diagnosis phase
is over. This round ships.

**One commit. Five items. All in the client. Then screenshots and stop.**

1. **A dungeon result must read as a dungeon result.** Reports currently name it
   `battle_b_...`, identical to an NPC raid, so the player cannot tell a dungeon run
   happened. Give it a type/marker and render it as a dungeon entry.
2. **The victory banner must name its source.** `checkVictoryMoment` fires the same generic
   "Battle resolved" for a dungeon and a raid — the owner confirmed he read an NPC raid's
   banner as his dungeon's outcome. Dungeon and raid must be distinguishable at a glance.
3. **Say won or lost, and say what to change.** The player loses to a tier-1 room with a
   weak squad — which may be correct — and is told nothing. A defeat rendered as a neutral
   "Battle resolved" is indistinguishable from nothing happening. State the outcome, and
   state the actionable next step ("your squad was too small"). **Change no balance numbers.**
4. **The key counter must state tier and usability.** "Dungeon keys held: 2" tells the
   player they can enter. Say which tier, and whether it is usable at their current
   commander level.
5. **`approach:` / `clash:` / `morale:` render as labels with empty values** in the assault
   modal. Three dangling colons. Fill them or drop them.

**If those five land with time left — one more, same class**, newly evidenced by the owner's
full-suite run: `test_art5_attack_modal_shell_shows_fast_under_latency_v1` fails because
**900 ms after a raid click there is no modal and no pending surface at all** — the test's own
words are "the player stares at dead air". That is the same defect as everything above:
the click happens, the screen says nothing. Show the modal shell immediately and fill it when
the data arrives.

**Acceptance:** before/after screenshots, desktop 1280x800 + mobile 390x844, in
`reports/ui_review/<slice>/`. Dev lane green. **Do not open a new diagnosis.** If something
turns out to be deeper than it looks, say so in one line and ship the rest.

### ~~0.0005 The dungeon DOES run~~ (settled — server is correct, see above)

Your instrumentation settled it: `apply_dungeon_raid` runs, consumes the key, writes a
report, and the player **loses**. Fourth round running where a premise handed to you from
this file was wrong and measurement corrected it. Right call to trace instead of read.

The precise distinction, because it matters: **the owner's symptom report was accurate; the
mechanism inferred from it was a guess.** He said "I click and nothing happens, keys don't
decrease" — that is real data about his experience. "The dungeon does not run" was my
invention on top of it, asserted as fact. From now on a symptom arrives labelled `guess`
until you measure it.

**But you filed the real bug as an aside, and it is not an aside.**

#### THE BUG: re-raiding an already-raided dungeon burns the key and produces no report

That is literally what the owner reported — *"the keys disappear and nothing shows up."*
And it is worse than an edge case: `CLAUDE.md` requires **exactly-once semantics for
anything that mints, burns or credits**, with a duplicate-application test mandatory. A key
burned with no corresponding result violates that invariant, and those tests are named in
this repo as the crown jewels.

**This is the round.** Reproduce it deliberately (raid a tile, raid it again), find where the
second run exits after consumption, and fix it so the key is either **not consumed** or the
run **produces a result**. Never one without the other.

- Write the **duplicate-application test first and watch it go red.** Mandatory for anything
  that burns an item — that rule is already in `CLAUDE.md`, not a new requirement.
- Decide and state which is correct: is a second raid on the same dungeon legal (and should
  produce a fresh result), or illegal (and should refuse **before** touching the key)?
  Whichever you choose, the refusal must reach the player in words they can act on.

#### Then the surfacing — this is why "nothing happens"

The server works and the player still experiences nothing. Three causes, all client-side:

1. **A dungeon report is named `battle_b_...`, indistinguishable from an NPC raid.** In
   Reports the player cannot tell a dungeon run happened at all. Give it a type/marker and
   surface it as a dungeon result.
2. **`checkVictoryMoment` fires the same generic "Battle resolved" for both.** The banner
   must name its source. Confirmed live by the owner: he read an NPC raid's banner as his
   dungeon's outcome.
3. **The player loses and is never told.** Losing to a tier-1 room with a weak squad may well
   be correct — but a defeat that renders as a neutral "Battle resolved" is indistinguishable
   from nothing happening. **The outcome must be legible: won or lost, and what to change.**
   Do not touch balance numbers; that is the owner's.

Cheap, same pass: `approach:` / `clash:` / `morale:` render as labels with empty values, and
the key counter shows a bare number without tier or usability.

#### Two standing consequences of this round

- **Never mutate the owner's live world.** You spent ~3 of his t1 keys and left two lost-run
  reports on `guest_00002`. You reported it honestly, which is right, but the rule from now
  on is: **copy the workdir before any mutating trace.** If a trace needs live state, say so
  and ask.
- **Restore what you can**: if his t1 keys can be returned without inventing state, do it and
  say exactly what you restored. If not, say that plainly so he is not surprised when he sits
  down to play.
- **The `0.007` answer is recorded and accepted**: `leaderboard_snapshots.jsonl` does have a
  consumer (`alliance_season_surface_v1.py`), the cadence gate writes it 100x less often, and
  alliance is VS1-hidden so no player sees it today. That is a real hidden side effect, not a
  non-issue — carry it into the wallet-snapshot slice as you proposed.

### ~~0.001 THE DUNGEON DOES NOT RUN~~ (superseded — it runs; see above)

The diet waits. The owner walked the dungeon and it is broken in three places at once, and
one of them explains why it has looked like it half-works for weeks.

**The key insight — he has been reading NPC raid results as dungeon results.** His own
screenshots, in order: `Raid sent → (3,-5)` (your class-1 wording, working), then
`Battle resolved — View battle report`. **That toast is the NPC raid resolving, not the
dungeon.** You flagged `checkVictoryMoment` firing off the RAID_RESULT feed as a `guess` —
it is now **confirmed**. It pops for any battle result and does not distinguish source.

So the player enters a dungeon, sees "Battle resolved", clicks through to Reports, and finds
no dungeon report — **because none was created. Nothing ran.** And it matches what he
reports independently: **the keys never decrease.**

**Three defects, all in the dungeon path:**

1. **Some dungeon tiles cannot be entered at all** — no way in.
2. **The ones that can be entered do not execute.** The assault modal opens
   (`(6|0) · Ruins · Tier 1`, `Squad 20 · 0`, tactics, `Enter dungeon`), the click goes
   through, and no dungeon report is produced.
3. **The key is never consumed.** `_consume_dungeon_key` calls
   `spend_items({key/dungeon_t1: 1})` — he holds keys from the tutorial. Determine which
   tier he actually holds and whether the run reaches consumption at all.

**Diagnose in that order and report before fixing.** (2) is the centre: trace one real
`Enter dungeon` click end to end — what is posted, what the tick handler does with it, what
it writes, and where it stops. Instrument it the way you instrumented the mint path; that
worked and reading alone has failed twice on this system.

**Also visible in the same modal and worth one line each:**

- `approach:`, `clash:`, `morale:` render as **labels with empty values**. Three dangling
  colons in the player's face.
- The victory banner must name its source. A dungeon result and an NPC raid result cannot
  produce the same undifferentiated "Battle resolved".

### 0.002 Two more from the same walk

**The map filter counts are not merely wrong — they are unstable.** Across consecutive polls
in his screenshots: `Enemies 55 → 41 → 55`, `NPC 0 → 13 → 0`, and `Dungeon 0` throughout with
roughly eight dungeon tiles visible. That is the `poi.type` vs `poi.kind` divergence an
outside review predicted, and the instability says the count reads a field that is not always
populated. Cheap to confirm, and it is the most visible lie on the map.

**The tick is 23s → ~8s on the owner's world.** Real improvement, and the cadence gate was
the right call — but you measured ~750ms on the aged test world. **8s means a second consumer
that the gate did not catch.** Profile his world specifically, not the test world, and say
where the remaining time goes. Do not fix it this round; report the number.

Still unfixed and seen again in this walk, for the record: `t2_found_village` leaking into a
report, "Raid: No village found at specified coordinates", and
"Strong NPC garrison — Has heavy garrison" saying the same thing twice.

### 0.005 The UI diet, first slice — AFTER the dungeon diagnosis.

The tick is shipped and the owner has spent a week receiving nothing but bug fixes and
discoveries. **This slice is the first thing in weeks that adds quality instead of removing
a lie**, and he sees it the moment he reloads. It is small on purpose. Do not extend it.

Two items, both removals, both zero-risk:

1. **`#studioCta` out of the HUD.** Studio is explicitly out of scope for the game
   (`PRODUCT_TRUTH`). A SaaS call-to-action in a strategy game's header is the single
   loudest "this is a tool, not a game" signal on the screen. Hard-hide it for VS1 — not a
   conditional that sometimes shows.
2. **The debug footer out of the player UI** — `apiState`, the village id, the tagline.
   Either gone, or behind `?dev=1`. A player should never see API state.

**Before removing anything, check what guards it.** In this repo every recorded decision is
a test, and you have already been bitten once: adding a gold button to the expedition card
tripped `hall.count("btn gold") <= 1`. If a guard pins either surface, **the guard does not
change — the plan does.** Report it and stop instead.

**Acceptance:** before/after screenshot pair, desktop 1280x800 and mobile 390x844, into
`reports/ui_review/<slice>/`, shown to the owner. Region zoom if the full-page capture times
out. Dev lane green. Then **stop** — do not start diet items 3-10, they are a later slice.

The rest of the diet (edge panel consolidation, rails, gating Market/Kingdom/Research behind
quest unlocks, the single `:root` skin) is planned and waiting. It is deliberately not in
this slice, because every long queue this week ended with context burned halfway.

### 0.007 One correction to the tick verdict — check before moving on

You closed golden-safe on "19 goldens passed, bytes identical". That may be **vacuous**.
This repo has already recorded that baseline golden worlds are short enough that
"baseline worlds contain no battles — nothing to regenerate". **If the golden worlds never
reach tick 100, the cadence gate never fires in them, and green proves nothing about the
gate.** That is the same shape as the vacuous `translate(` assertion you caught in `r17b`.

One concrete check, cheap: **does anything consume `leaderboard_snapshots.jsonl`?** If a UI
surface, season resolution, or report reads those snapshots, writing them 100x less often
changes what the player sees, and that is a real regression hiding behind a green suite.
Answer it, record it, then move on.

Also: your `LOOP-STATE.md` edit failed and you moved on. That file is what carries state into
the next session — P36 and a commit message are not a substitute. Land it.

### 0.01 The tick — DECIDED: (b), the cadence gate. Ship it. (SHIPPED `12d187f`)

Excellent measurement. The proof is the inversion — a world at tick 12281 with a smaller
ledger is *faster* than one at 6825 with a bigger one. That kills "it degrades with age"
and pins it on ledger size. Clean.

**Take (b), and not because it is cheaper — because it is more correct.**
`check_stagnation` carries `window_ticks=1000` and runs **every tick**. A check whose window
is a thousand ticks has no business running a thousand times per window. That is a design
error, and gating the cadence fixes the design rather than papering over it.

Constraints:

- Pick N so the worst-case hitch is acceptable on the owner's world, and state the
  arithmetic. Detection latency grows by N ticks against a 1000-tick window — say what
  percentage that is, so the trade is visible rather than assumed.
- **Do not touch the economy math.** Only when the guardian runs, never what it computes.
- **Goldens twice, byte-diffed**, plus any deterministic gate twice. If bytes move, ship
  nothing and report — a cadence change should not move them, and if it does, something
  else is wrong.
- Record in `LOOP-STATE.md` what the owner's tick interval is before and after, measured,
  not estimated.

**(a), the wallet snapshot, is the real fix and it stays queued.** Incremental fold at
append, O(1) read. It touches economy truth, so it gets its own slice with its own golden
proof, once the game is playable again. Note it in P36 as the planned follow-up, not as
abandoned.

### 0.015 Queued, after the current fixes — rebuild the lane from what protects runtime

You measured the apparatus: ~500 of 1395 files protect runtime, ~750 protect nothing, real
physical-mouse coverage is three files, and the dev lane's 293 files **exclude** the browser,
aged, depth and dungeon-contract tests that encode the owner's complaints and were red all
week.

That is why "lane green" and "game broken" coexisted for years, and it is fixable once:
**rebuild the lane's globs around the runtime-protecting set.** It is not new machinery — no
new gates, no new tools, no dashboards. It is a selection change on tests that already exist.

Do not start it now. It goes after the tick, the flags, and the display count. When you do:
propose the new glob set and the resulting file count and runtime **first**, and let the
owner see the trade before anything changes.

### 0.02 The fresh-world flags — DECIDED. Own slice, goldens first.

You measured it and it is the biggest structural finding of the week: a freshly minted
world has `dungeon.run_enabled: False`, no `hero_model_enabled`, and
**`require_dungeon_key: False`**. `True` is written only by dev harnesses in `tools/`
(`serve_and_smoke_v1.py`, comment *"PLAYED world only"*). The real server only reads the
flag and refuses. So every green dungeon test runs against a **patched** world, and the
world the game actually produces has the dungeon off.

**Owner's decision: the flags belong in `DEFAULTS`.** `GAME_CONTRACT` article 7 requires
the dungeon; the minted world must match the contract, not a demo patch. Note the third
divergence too — `require_dungeon_key: False` means a fresh world does not require keys at
all, so the entire key economy is off by default.

**How to land it, in this order — it is its own slice, not a one-line edit:**

1. **Determinism first.** The flag was turned off "for baseline stability". Before changing
   anything, establish whether turning it on changes golden bytes: run the golden suite and
   any deterministic gate **twice**, diff. If goldens move, stop and report — that is a
   different conversation.
2. Then set `run_enabled`, `hero_model_enabled` and `require_dungeon_key` in `DEFAULTS` so a
   minted world matches what the contract promises.
3. Remove the `serve_and_smoke` boot-patch **only if** step 2 makes it redundant. If it does
   something else too, leave it and say what.
4. Verify a freshly minted world now resolves all three the same three ways as before
   (server workdir, loader, raw file).

If goldens move at step 1, ship nothing and report. The flag is a reversible valve; the
golden baselines are not.

### 0.05 (resolved) the earlier stall report

The owner's earlier "tick stuck at ~0s / choice failed" resolved itself: ticks were
advancing, just very slowly, and the expedition eventually completed. The busy toast was
the client waiting on a 20-second tick. Root is (b) above — same defect, different symptom.

### ~~0.0 LIVE REPRODUCTION FROM THE OWNER'S SEAT~~

The owner walked the expedition himself and hit the exact failure that
`test_expedition_full_chain_via_clicks_v1` has been red on. **First time anyone has seen it
from the player's seat.** Observed, on the launcher world (:8080), tick 6675:

- Expedition hall shows **"Expedition in progress"** with a **"Continue adventure"** CTA
- The tick chip reads **`tick 6675 · next in ~0s`** — the countdown is stuck at zero
- Clicking produces the busy toast **"Still working on your last order — one moment…"**
- After a while the attempt ends in **"choice failed"**
- `Dungeon keys held: 0` — and the key is granted at claim, which he never reaches

**Two candidate roots. Discriminate first, do not guess:**

1. **The tick actually stalled server-side** — nothing resolves, every queued action hangs,
   and this is not an expedition bug at all but the whole game stopping. Note the world was
   at ~3350 this morning and is now at 6675, so it *has* been running.
2. **The client's busy mutex never cleared** — a request never returned or an exception left
   `S.busy` set, so every later click is swallowed by the busy toast and the tick chip
   freezes because the poll is blocked. The frozen countdown would then be a symptom, not
   the cause.

The owner is checking the cheap discriminator (do resources keep increasing on their own).
**Do not wait for him** — determine it yourself against the running :8080 world: is the
server tick advancing independently of the client?

Then find the actual cause. Relevant history: an earlier stall on this project was **not**
in the tick itself but in a read-storm over 25k reports plus an unbounded directory. This
world has been running all day. Check accumulation before assuming the scheduler.

**Report first.** Fix only if the cause is unambiguous and the fix is small; anything that
touches the tick loop or the busy mutex globally gets described, not shipped.

This also settles the question the owner was trying to answer: **whether a real player now
receives the t1 key is still unknown**, because he cannot reach the claim.

### 0.1 Two minutes: what does a BRAND NEW world get?

`world_config.py` defaults are `dungeon.run_enabled: False` and
`hero_model_enabled: False`. The owner's running world has both `True` because its workdir
config overrides them. **Nobody has checked what a freshly minted world gets.**

Create a new world through the normal path (`init_workdir` / the launcher, not a test
fixture) and read the resolved values the same three ways you did before: server's own
workdir, loader over that path, raw file.

- If a fresh world gets `True` → good, say so, move on.
- If it gets `False` → **the first player to ever start a new world arrives with the
  dungeon switched off**, every green dungeon test is about a world nobody plays, and this
  jumps ahead of everything. Report it; **do not flip the flag yourself** — what the player
  receives is the owner's call.

This is worth more than all the remaining failures combined and it costs two minutes.

### 1. Then the four remaining failures, one commit each

- **units schema — decided, proceed:** widen the schema to allow `tier: 0` for base units.
  Militia/archer/scout are the untrained baseline, not tier-1 upgrades — `spear_t1` is
  tier 1, and forcing militia into tier 1 would collapse a real distinction. Document the
  reason in the schema so the next reader does not "fix" it back.
- `t2_hold_the_line` — missing CS title.
- The two `json.dumps` hygiene guards.
- `r15b` and `r17b` — **report only**, no fixes.

### 2. Then the lane question, in `LOOP-STATE.md`

Not just "why are ~2900 tests outside the lane". An external audit puts a sharper number
on it: of the tests that **do** run, only roughly 35-45% protect runtime — the rest assert
strings in source files, walk checklists, or gate on docs and version numbers. Real
physical-mouse coverage exists in about three files.

So answer both halves: **which tests outside the lane protect runtime, and which tests
inside the lane protect nothing?** Report counts. Change nothing. The owner decides what
the lane becomes once he can see the shape.

---

## Superseded — item 1, now closed

Item 1 shipped as `46ad1c7`. Your diagnosis was right and both of the owner's premises were
wrong: the red test was a `farm` vs `crop_field` setup error, not a key tier, **and** the
t2 key is the designed tier-2 key (`TUTORIAL_KEY_ITEM` in the causal gate), not spurious.
You disproved B before shipping it, did the RED proof, checked the manifest diff for
foreign entries, and cleared std2 with evidence. That is the standard.

**Still open and not yours:** nobody has confirmed in a browser that a real player now
receives the t1 key. The owner is doing that walk himself.

### ~~Item 1 — the owner's diagnosis was WRONG. Yours is right. Proceed with A+B.~~

You were told the red test was caused by the tutorial minting a t2 key. **That was wrong,
and it was wrong the same way we keep warning about: it was read off a test dump instead
of measured.** Your instrumentation settled it — during the expedition there is exactly
one mint (`{book/basic, key/dungeon_t2:2}`), onboarding sits at `step_index: 1` with
`ux.rewards: {}`, and the chain never reaches `step_first_expedition`, which is the
designed source of the t1 key.

You also proved the proposed fix would regress a **green** contract (causal gate t1:1 → 2),
reverted it, corrected your own earlier assumption about `bp/unit_spear_t1` mid-flight, and
escalated instead of silently overriding the brief. That is exactly right.

**Approved: A + B.**

- **A — fix the test's building name** (`farm` → `crop_field`, build and assert). This is
  not weakening a guard: the test's *setup* never reached the step it claimed to test, so
  it was failing for an unrelated reason and passing on nothing. Correcting it makes it
  exercise the path the real client actually posts (`next_action_chip.js:107`).
  **One requirement:** after fixing the setup, prove the test can still go **red** — break
  the key grant deliberately, confirm it catches it, restore. Otherwise we have only
  swapped one vacuous pass for another.
- **B — remove the spurious `key/dungeon_t2` and the `key_drop_table` roll** from
  `tutorial_keyrun.json`. The player currently receives two keys they cannot use (t2 is
  gated behind hero level >= 2), which reads as "I have a key and the dungeon refuses me".
  Confirm the causal gate stays green.

### C — record it, and answer one cheap question before deferring it

You filed `farm` vs `crop_field` as "out of scope". Record it first, because it is not a
naming nit — **it is P8 with a victim.** `PROGRESSION_INTEGRITY` already records that
`VILLAGE_BUILD_START` accepts any string as a building. You have now found that
`economy_costs.py` declares **two separate buildings** with different costs, that
`player_flow_v1.py:85` translates one into the other with the comment *"ring slots use
crop_field; quest copy says farm"*, and that quest copy says "farm".

So: **anything that posts `farm` builds a building that satisfies nothing**, and the player
wedges exactly as the test did.

**The cheap question, answer it this round:** grep every live path — client JS, quest
content, deck actions, quick routes — for anything that sends or expects `farm`. If the
only offender was the test, this is latent and gets a P-number and a queue slot. **If any
player-reachable path sends `farm`, it is live, it is a wedge, and it jumps the queue.**
Report which. Do not start the six-file unification either way.

### Then the remaining failures, one commit each

Order unchanged from below: units schema tier, cs i18n for `t2_hold_the_line`, the two
`json.dumps` hygiene guards, then `std2` (determine whether the class-1 change caused it —
**do not weaken the assertion**), then report-only on `r15b` and `r17b`.

---

## Superseded — the owner's original item 1 (kept so the error is visible)

### ~~1. The tutorial grants the WRONG KEY TIER — fix this first~~

`test_first_expedition_grants_t1_key_exactly_once_v1` fails, and its dump shows what the
player actually holds after the tutorial:

```
{'book/basic': 1, 'bp/unit_spear_t1': 1, 'key/dungeon_t2': 2, 'unitgear/spear_t1': 5}
```

**Two `key/dungeon_t2`, zero `key/dungeon_t1`.** The tutorial expedition mints a **tier 2**
key. Tier 2 is gated behind hero level >= 2 or equipment. So the tutorial hands the player
a key they cannot use, and the dungeon then correctly refuses them with
`dungeon_key_required`.

This is very likely the single root under: "Dungeon keys held: 0", the dungeon rejection,
and the whole expedition → key → dungeon → gear chain being dead. Find where the tutorial
reward is authored, determine whether t2 is a typo or a deliberate change that was never
followed through, and fix it so the tutorial grants **exactly one t1 key, exactly once**.

**Acceptance:** the test goes green, and it must go **red replayed against the current
commit** first so you know the test is really what fixed it. Then the exactly-once
property still holds under extra ticks and restart — this mints an item, so a duplicate
test is mandatory.

### 2. The expedition chain never reaches claim by clicking

`test_expedition_full_chain_via_clicks_v1` — *"expedition never reached claim state via
click choices"*. The choice modal renders (the owner has a screenshot of
"Force the stone door" / "Slip through a crack") but clicking through never resolves to a
reward. That is the other half of the same chain.

Diagnose first, report where it stalls, then fix. If (1) turns out to unblock it, say so.

### 3. Then the five small ones, one commit each, in this order

- `test_units_schema_valid_extended_roster` — `militia` has `tier: 0`, schema wants 1-3.
  Your own P9 single-source change introduced this and the lane never ran the test. Decide:
  give base units tier 1, or widen the schema to allow 0 for untrained units. State which
  and why.
- `test_tutorial_quest_ids_have_cs_i18n_keys` — `t2_hold_the_line` has no Czech title.
- The two `json.dumps` hygiene guards — `tools/art7_click_acceptance_v1.py` (yours, from
  the acceptance-driver work) plus `player_60min_autoplayer_v1.py` and
  `serve_and_smoke_v1.py`. Add `sort_keys=True` / `ensure_ascii=False`. Trivial, zero risk.
- `test_std2_rapid_train_clicks_are_not_silently_dropped_v1` — **check whether today's
  class-1 change caused this.** The only toast captured was "Still working on your last
  order", i.e. the player did get honest busy feedback, but the test wants success + busy.
  Determine whether the behaviour is correct and the assertion is too strict, or whether a
  success toast stopped firing. **Do not weaken the assertion to get green** — if the
  contract is wrong, say so and stop; only the owner unmakes a recorded decision.

### 4. Report on, do not fix yet

- `test_r15b_aged_tile_modal_has_actionable_cta_v1` — zero CTAs on an aged scouted tile.
  Note the fixture logs show `POST /api/game/command → 400` and
  `POST /api/game/quick/scout → 400` during setup, so the tile may not actually be scouted
  and the empty modal may be correct. **Determine which**, because the test is named for a
  symptom the owner reported five times.
- `test_r17b` — the drag pans visually (transform is set) but `S._mapPanX/Y` stays ~0.
  Real state bug or test artifact?

---

## The lane question — answer it, do not act on it

At the end, in `LOOP-STATE.md`, answer one question: **why do ~2900 tests sit outside the
dev lane, and which of them encode player-visible contracts?** Do not restructure the lane
this round. The owner decides that once he knows the size.

---

## Postponed to the round after (do not start)

The display-surface count, the three leads from the outside review (filter `poi.type` vs
`poi.kind`; NPC filter counting all POIs; `allow_gear_equip` possibly gating equip), the
`ao-start-train` navigation-button-named-as-action finding, classes 3/4/6, B2, the two
guards, B6-D22.

E (visual) and F (economy) stay with the owner.
