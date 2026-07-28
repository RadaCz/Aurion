# NEXT — direction from the owner's CEO seat

_Round written: 2026-07-22. THIS OVERRIDES THE LOOP. Do this first, before any backlog item._

---

## TOP PRIORITY 2026-07-22 (part 3) — THE MECHANICS ARE NOT DONE. THEY ARE DISCONNECTED.

**Correction to part 2: "the mechanics work end to end" was wrong.** A live Playwright
playtest (to tick 159) + six subsystem readers over config/engine found 61 source-verified
findings, and the CEO seat re-derived the two load-bearing ones directly in code:

- **Combat pays ~nothing.** `battle_v1.py:1086` `loot_percent` = 0.80 %, while
  `scout_intel_v1.py:252` promises `resources * 0.3` = 30 %. A 37× lie between what scout
  says and what a won raid delivers.
- **The one real decision is hardcoded.** `combat.js:1449` always sends `choice:"hold"` —
  breach/hold/gamble exists in the engine, the client never lets the player pick.

The engine is release-grade (clean console, full loop, mobile + Czech work, first-victory
moment is good). But the systems stopped handing information to each other, so the game plays
like a to-do list that clicks itself with no stake. **This converges with the owner's own
pasted F0–F6 plan — two independent routes, same diagnosis:** the problem is disconnected
wiring, fake/hidden decisions, and dishonest feedback — NOT missing systems, NOT (only) the
look. The Tiny Swords skin is done and committed (not wasted, reversible), but polish is no
longer the lead — **wiring and honesty are.**

Full design + finding→fix table: `docs/AURION_FINISHED_GAME_DESIGN_v1.md` (commit `746cbd4`).
Intent-vs-reality map already produced: `docs/INTENT_VS_REALITY_v1.md`.

### STATUS 2026-07-25 (eve) — B1/B2/B4 shipped; B3 = fix gear-supply, do NOT nerf the dungeon.

Front ~20 min = friend-ready (real play). Back-half blockers: B1 silent dungeon loss FIXED
(b91d39b+37ab14f — real hole was the replay across 3 layers + recency dropping the hash-named
report), B2 guided rail stall FIXED (b837814 — P34.2 drip secretly escalated the tutorial camp to
50 militia + recommended=1.5x garrison; capped recommended=6 + drip=6, golden byte-identical,
flagged for playtest), B4 EN-in-CS on primary CTA FIXED (d17d570 — train_militia_5 bypassed i18n),
`Result: Result:` fixed (6447274). Each red-first.

**B3 (dungeon un-clearable by guided party) — DECIDED: fix the GEAR SUPPLY, do NOT soften the
dungeon.** The difficulty is a deliberate calibration ("8 bare militia FAIL room 1, gear decides"
is in tests) — nerfing it dissolves a recorded decision (anti-pattern). Intended clearing party =
3 militia + 5 spear_t1 (fits cap 8 at L1; commander levels IN-run at 100 XP/room, so L1 is fine).
The bug is the guided player never RECEIVES the 5 spear_t1 (playtester's gear panel was empty). So:
(1) trace where the spear_t1 are meant to come from (arm-villager step / tutorial-expedition drop)
and why the panel was empty; (2) fix that supply chain + make the rail walk the player through
"arm your squad" before the dungeon (raid -> arm squad w/ spear_t1 -> expedition -> key -> dungeon);
(3) re-verify LIVE with a real guided party (never a hand-set commander — the #24/B3 lesson). If the
spear_t1 supply is fundamentally absent in early game (not just unwired), STOP and report — that's a
content gap, not a number. Do NOT raise hero-XP (b) unless in-run leveling proves broken.

Then the lower-severity list (threat chip at CALM, replay eats patrol window, expedition 1st-click
reject, cosmetics). Add no new systems. HARD RULE stands: verify the back half with the party a real
guided player has, live drive, never a rigged commander.
### STATUS 2026-07-23 — 8 slices shipped & pushed; next = golden batch in FRESH context

SHIPPED (verified, on origin/main): `805a2cb` raid pays ~20% (unit bug: float loot_percent
was read ×100 → 0.2%; now fraction → 20%; also max_loot_percent 1%→100% cap bug),
`fed3aa8` dungeon key store end-to-end + exactly-once, `a95c867` breach/hold/gamble surfaced,
`5b2cfef` post-chain `first_combat_done` regression, `48b7791` scout promises 20% not 30%,
`5fdce13` EN copy leak, `a066a51` raw-id toast. Dev lane 5 fail = pre-existing owner WIP
(dirty village.js etc.), proven not from these slices (stash-proof ×2).

DECIDED (CEO, 2026-07-23) so the golden batch is unblocked — no more owner input needed:
- **Loot stays 20%.** But it's COUPLED: raiding now pays with no cost → snowball risk. The
  economy-pressure + upkeep + threat batch is what makes it a real choice, so do it FIRST.
- **Warehouse cap SSOT = `production_engine` (1200+250/wh).** `tick_runner._village_resource_cap`
  delegates to it; the +250/+200 lie dies because display and storage agree.
- **Hero XP: unify on `xp//100`** (heroes.py canonical), delete the expeditions spend-loop,
  and rescale expedition XP so a hero reaches **L2 in ~2–3 expeditions** and ~L5 by midgame
  (CC picks the exact per-success number, ships behind a flag, flags for playtest).

NEXT (all golden-heavy → **do at the START of a fresh session, one slice at a time, golden
gate run TWICE byte-identical, each flagged for owner playtest**), in retention order:
1. **Economy has stake** — build costs/times up, start resources down (decisions ~30–90 s),
   enable upkeep, training cooldown, + a real threat/retaliation beat. Completes the "no
   stake" fix now that loot pays.
2. **Hero XP** unify + rescale (per decision above).
3. **Warehouse cap** honesty (per decision above).
Leave the owner-dirty UI files (`player_flow_v1.py` post-chain goal, `shell.js` CTA-opens-
scene, further `combat.js`) until the worktree settles — do NOT hunk-fight in-flight work.

### THE DIRECTION — Tier A now, Tier B behind small flagged diffs (owner-approved 2026-07-22)

**Tier A (wiring / correctness / copy) — CEO-authorized, run top-down now.** Each a
red-first verified slice like `a066a51`, one slice = one commit:
- dungeon key store end-to-end (keys mint into `inventory.json` but read/spend from
  `items.json` → tier ladder severed, quest 12/19 uncompletable). **Mints/burns tier
  currency → mandatory duplicate-application / exactly-once test or do not ship.**
- post-chain regression `quests_v1.py:1215` dropping `first_combat_done`
- storage "+250 delivered +200" lie; dead `mvp_balance.json`; double hero-XP formula
- reveal breach/hold/gamble in the client (stop hardcoding "hold")
- showcase CTAs open their screen instead of silently self-clicking
- make scout's loot promise match the real loot number (honesty)

**Tier B (balance numbers) — approved, but ship each behind the smallest possible diff and
flag it for the owner to judge by playing** (named mistake #10 — never change feel silently;
these are reversible config, he can playtest them back). CC proposes exact values within this
intent:
- **Loot:** one number in `battle_v1` AND `scout_intel_v1` so they agree — target ~20 %.
- **Economy:** start resources down, build costs/times up, decisions ~30–90 s.
- **Training:** nonzero cooldown + enable upkeep (today 100 militia in 6 s, free).
- **Craft:** shards craft one rarity up or cheaper; higher salvage yield.
- **Threat:** a real counterattack beat in round 1.

Order: Tier A correctness first, then Tier B numbers. Per-slice verdict
(verified/partial/failed). Golden + dev lane green before each commit. Full ordered list in
§10 of the design doc.

### VISUAL WORK — DONE, DEMOTED (do not lead with this)

The Tiny Swords art pass is COMPLETE and committed (buildings/fields sprites, grass terrain,
grounding shadows `7fe15ed`, dirt paths `d15bef3`, scatter `a26d816`, plow furrows `340e5e8`;
before/after `reports/ui_review/tiny_swords_village/AA_before_after_scene.png`). The scene is
art-complete. **Do NOT start new visual/HUD-diet slices until Tier A + Tier B above are
closed** — wiring and honesty lead now, not polish. The remaining visual slices below
(village layout, HUD diet, single :root skin) are PARKED for after the game actually bites.

---

<details>
<summary>PARKED — remaining visual slices (after Tier A/B)</summary>

**Slice 1 — the village buildings + fields.** Wire the Tiny Swords building/field/terrain
PNGs into the village scene (`building_sprites.js` / scene art / the field ring) so the
grey placeholder buildings become the fairytale sprites. Just the village view. Not the
map, not the units, not the HUD — those are later slices.

- Inventory what the pack actually contains first (list the PNGs), then map each in-game
  building (crop field, lumberyard, clay pit, iron mine, barracks, workshop/forge, market,
  HQ/village center) to the closest Tiny Swords sprite. Where the pack has no match, note
  it and keep the current sprite — do not invent.
- One consistent style. The whole point is to replace the ten-layer inconsistency with one
  coherent look, so everything in this slice comes from Tiny Swords.
- **Acceptance = the owner's eyes, via screenshots.** Before/after of the village scene,
  desktop 1280x800 + mobile 390x844, into `reports/ui_review/tiny_swords_village/`. He
  judges "does this look like a game now" from the images — that is the whole test. Dev
  lane green (no inline onclick, i18n, etc. still hold).
- Respect the guardrails: player art goes through the canonical `play.html` + `aurion_web`,
  no inline handlers, keep it LF, small diff.

GREEN-LIT by the owner 2026-07-22: the pixel-art Tiny Swords look works for him. Proceed
through the remaining slices, one per session, each with before/after screenshots:

1. **Finish the buildings** — size them up so the castle reads properly (owner approved
   bigger), not a 56px blob.
2. **Fields** — frame-extract the animated Tree/Sheep spritesheets so crop/lumber/clay/iron
   tiles get their sprites too (deferred in slice 1 because they are multi-frame sheets).
3. **The UI diet — the owner asked for it; it is the answer to "runs but isn't unified."**
   The NORTH STAR, from how real strategy games (Travian, mobile RTS) actually work — this
   is direction, not just a delete list:
   - **The world is the interface.** Travian has no floating panels — the village *is* the
     UI; you click buildings in the scene. Aurion has a village scene buried under floating
     panels that fight each other. The diet is not "remove chrome," it is "let the scene be
     the interface and stop the panels from competing."
   - **One primary action, always visible.** Right now CURRENT TASK, ACTIVE ORDERS, and the
     "Focus" chip are three surfaces all answering "what do I do next." Collapse them to ONE.
   - **Progressive disclosure.** Show the one next action; defer the rest (Market/Kingdom/
     Season/Research advanced) behind More or an unlock. Do not surface everything at once.

   Order of slices (each its own before/after commit):
   a. **Debug footer out** (tagline · version · raw apiState) — no guard pins it, clean removal.
   b. **Studio CTA — DECIDED: hide it behind `vertical_slice.ui_hide`, do NOT delete.** Two
      guards (`test_human_playtest_wiring_v1`, `test_ui_unification_v1`) encode the old
      "Studio is part of the game" decision, but PRODUCT_TRUTH says Studio is out of scope
      for the game — so the guard pins a superseded decision. Gate the CTA behind the
      existing vertical-slice hide mechanism (the same one that hides unfinished systems):
      it disappears from the player's view, the element/testid/monetization code stay intact,
      no guard breaks, and one flag brings it back if Studio ever returns to scope. Do NOT
      physically delete it and do NOT hand-edit those two guards — that unmakes a recorded
      decision, which is owner-gated.
   c. **Collapse the three "what next" surfaces into one primary CTA.** Biggest single win —
      this is the "panels fighting each other" the owner sees. One clear next action.
   d. **Gate advanced systems (Market/Kingdom/Season) behind More/unlock** if not already.
   e. **One calmer `:root` skin** replacing the ten stylesheets — its OWN session, a real
      refactor, last. Do not attempt inside another slice.
4. **UNIFY THE SCENE — this is the real "not unified" problem, do it NEXT, before the HUD diet.**
   The owner (2026-07-22, with screenshot) nailed it: the buildings are now Tiny Swords
   pixel-art, but the **ground/background is still a smooth CSS gradient and the fields are
   still old SVG circles** — two art styles colliding on one screen. That collision IS the
   "runs but isn't unified" feeling. Fix it so the WHOLE scene is one pixel-art world:
   - **Ground/background:** replace the CSS gradient scene backdrop with Tiny Swords terrain
     (the pack HAS grass/ground/tile art — inventory it). The village should sit on a
     pixel-art grass field, not a gradient.
   - **Field plots:** the crop/lumber/clay/iron ring circles are still old SVG — bring them
     into the same terrain/tile style so they read as part of the world.
   - **Reduce the ambient trees** — the owner is right, a tree at every field is too many
     and repetitive. Lower the density (one line, `VILLAGE_AMBIENT`); scatter, don't ring.
   - Screenshot before/after each, his eye judges. Do NOT touch village layout/arrangement
     yet — it can't be judged while the scene is half-one-style, half-another. Once the
     terrain is unified and trees thinned, THEN the layout becomes judgeable and the owner
     decides if it needs rearranging.
5. **ART-DIRECTION PASS (owner asked for a designer's eye, 2026-07-22) — before layout/diet.**
   The scene is "competent indie" but not yet "polished." The diagnosis, in impact order —
   each its own slice, before/after, screenshot for the owner:
   - **(1, biggest) Ground the sprites.** Buildings and trees float — they read as stickers
     on grass because nothing anchors them. Add a soft translucent elliptical CONTACT SHADOW
     under every building and tree, **all cast the same direction** (one light source, e.g.
     top-left). Reconcile with Tiny Swords' built-in sprite shadows so light doesn't come
     from two directions. This single change is the largest jump from "sticker" to "stands
     in the world." **Stop after this and show the owner — it may be enough on its own.**
   - **(2) Give the scene structure.** Tiny Swords has path/road tiles. Run a deterministic
     path from the village center to the buildings — turns "objects scattered on a lawn"
     into "a settlement." This is what makes Travian villages legible.
   - **(3) Break the tiling.** The grass repeats uniformly (reads as wallpaper). Scatter a
     few pack decorations (rocks, flowers, bushes) deterministically so the eye stops seeing
     the grid. Sparse, not busy.
   - **(4) Fields as crops.** Empty field plots are still abstract circles. Where the pack
     has farm/crop art, give plots tilled rows with crops instead of "circle + button" so
     they read as landscape.
   North star: "anchor the objects and compose the scene" — not add more, but give what's
   there a shadow, a path, and light from one direction.
6. Then unit figures, then the HUD diet (section 3 above).

**Screenshot every slice for the owner.** His eye is the acceptance test for all of this —
"does this look like one coherent game now," not a pass/fail he can automate. The mechanics
are done and mapped (INTENT_VS_REALITY: nothing core is MISSING); everything left is making
it cohere and look right.

Also from the map: a whole **magic/spells system is shipped but undocumented** — record it
in PRODUCT_TRUTH or gate it behind `vertical_slice.ui_hide`; do not leave a live system
undocumented. Small housekeeping slice, after the visual work.

</details>

### (done, kept) working world minted
owner URL http://127.0.0.1:8080/play.html?fresh=1 — two-server race killed, bloated
303-player world set aside, clean single mint, founding proven on :8080.

The owner launched `AURION.cmd play` and the village never founds — it hangs on
"Founding village…". He is exhausted and done chasing this. **Your job this round is to make
the game actually playable for him and REPORT ONE URL THAT WORKS. Do not ask him to run
commands, kill processes, or make decisions. You have bash on his Windows machine — you do
all of it.**

### What is wrong (already measured by the CEO seat, confirm then act)

The launcher's smoke log shows `[game_beta_start] FAIL st=0` and `AURION_ONLINE_TRUTH_FAIL`.
The workdir `_aurion_work_root/serve_and_smoke/game_work` shows:

- `ops/dao_audit_errors.jsonl`: **`WinError 5` (access denied) renaming `world.json.tmp` →
  `world.json`** at ticks 8223, 8291 — the named-mistake-9 signature: **two server processes
  racing the same workdir.** That is why `beta/start` cannot persist a new player → the
  village never founds.
- **259 players, tick ~8291** — a bloated world from dozens of sessions, slow and corrupt.
- Market is clean (2 NPC offers) — C1 held; not the cause.

### Do this, in order, on his machine — no owner steps

1. **Kill every running game server process.** `taskkill /F /IM python.exe` (Windows) or the
   equivalent — clear the zombie processes racing the workdir. Verify port 8080 is free.
2. **Set the bloated world aside — do NOT delete it.** Rename
   `_aurion_work_root/serve_and_smoke/game_work` to `…/game_work.bloated_259players_<date>`
   so a clean mint replaces it. (Rename, never delete — standing rule.)
3. **Launch one clean server** through the real player path (`AURION.cmd play` /
   `play_launcher_v1`) so the fresh world gets the serve_and_smoke dungeon overrides
   (`run_enabled`/`hero_model_enabled`/`require_dungeon_key` = True).
4. **PROVE it is playable before you report.** Drive the real founding path (beta/start →
   village founds → resources present → map loads → a dungeon tile is enterable). Not a unit
   test — the actual `:8080` flow a player hits. If founding still hangs, you are not done;
   find why and fix it.
5. **Then write the owner ONE line:** the exact URL to open, confirming the village founds,
   the tick is healthy, and the dungeon is live. Nothing else.

### Constraints

- Copy anything before mutating if it holds state he might want; but the bloated world is
  set aside by rename, so no data is lost.
- If `beta/start` still fails after a clean single-server mint, that IS a real product bug —
  STOP RULE: trace it, report exactly where it dies, do not hand it back to the owner.
- The 15-min loop is paused for this — this is the only thing that matters until he has a URL
  that works.

---

## After he has a working world — resume the backlog

D2 (architecture-map regen script + guard), then E/F. But nothing resumes until the owner
can open the game and play. Getting him a playable world he can send to friends is the whole
point; everything else is secondary.
