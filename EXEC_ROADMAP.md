# AURION — Consultant Audit & Executable Roadmap

_Audit date: 2026-07-06. Written to be executed by Claude with `CLAUDE.md` loaded. Radek reads the verdict; the model executes the briefs._

## Status update (2026-07-10 re-audit)

| Move | Status |
|---|---|
| 1 — Backup + git remote | **DONE** — repo re-rooted at the v36 folder, branch `main`, private remote `origin` = github.com/RadaCz/Aurion. Residual: unpushed local commits accumulate (sessions can't push); Radek pushes after each batch. |
| 2 — 5 real playtesters | **OPEN — now the single top priority.** TCF gate PASS, playable-beta gate unblocked, full suite 3506 green, first playtest explicitly "unblocked" (commit `1d2fbdc`). Nothing engineering-side remains. |
| 3 — Clean the tree | **DONE** — worktree is clean apart from report churn + a few phantom-dirty (CRLF) files; parallel-session work merges via `claude/*` branches. |
| 4 — Studio: 1 customer in 14 days | **OPEN, clock not started** — Stripe keys still not created; n8n intake loop built instead (supply, not demand). Day-14 rule applies from whenever Radek sends the first 20 DMs. |
| 5 — Cut gate pyramid | **OPEN** — untouched; safe now that Moves 1+3 are done. |

The 2026-07-07..10 wave (combat depth, scout unit, threat/defense, i18n, UI clarity — ~70 commits) was high-quality Stop-rule-1 territory: more depth before any external player. It's shipped and good — but the next unit of effort belongs to Move 2, not more systems.

## The audit in one paragraph

This is a world-class factory with no shipping dock. Two products exist — a game at v708 and a Studio with a priced catalog ($29–$199) — and both have **zero external users and zero revenue**. The engineering machine is extraordinary: ~1,100 test files, 41 verification gates, deterministic golden baselines, 700+ internal versions. The distribution machine does not exist: never deployed, Stripe never turned on, no off-site backup, every "playtest" in `reports/playtests/` is self-play or an autoplayer. The last 8 days of git history (63 commits) show the pattern precisely: depth systems for a game nobody plays (Jul 3–4), then a pivot to building a *third* product — an agent-service automation platform (16 commits, Jul 5–6) — instead of selling either of the first two. The constraint stopped being "can we build it" a long time ago. It is now "will a human touch it", and that question only gets answered by the owner-gated steps that keep getting deferred: deploy, invite, charge.

### Where the time actually goes (evidence)

| Activity | Evidence | Users served |
|---|---|---|
| Game depth systems | hero gear D2, squad gear, tier-2 dungeons, mythic drops — all within last 72h of game work; ~15 systems wired with no UI | 0 |
| Proof machinery | 41 gate tools in a pyramid, 33 `V*_AGENT_REPORT.md`, PASS ×2/×3 ceremonies, self-play audit docs | 0 |
| New product #3 | `studio(agent-service)` + n8n bridge, 16 commits in 2 days | 0 |
| Distribution, sales, backup | — | (nothing to serve) |

Pricing is **not** the bottleneck — the catalog is priced plausibly. The checkout (Stripe live) and traffic (any outreach at all) are the bottleneck. The game correctly has no monetization yet; its bottleneck is testers.

---

## Ranked moves

### Move 1 — Off-site backup + git remote (today, ~30 min)

**Why first:** the entire project exists on one disk, local git only, and the `Aurion.zip` backup was deleted during cleanup. Expected value of this move = (probability of disk failure) × (everything). Nothing else on this list matters if the disk dies. It also unblocks Move 3 (you can't safely land/discard WIP without a backup).

**Steps:**
1. Radek creates a **private** GitHub repo (empty, no README) — owner action, 5 minutes.
2. From `Aurion\`: `git remote add origin <url>`, `git push -u origin master`.
3. Verify on github.com that the latest commit hash matches `git log -1`.
4. Zip the *uncommitted* state too (worktree including untracked, plus `..\_aurion_work_root\`) to a second location (cloud drive / second disk) — the dirty tree currently holds unlanded work (D2, owner stashes) that no commit protects.
5. Recurring: push after every landed slice (add to the `aurion-slice-commit` habit).

**Done looks like:** `git remote -v` shows origin; push succeeded; a dated zip of the dirty state exists outside this disk; hash verified.

**Brief for the executing model:** "Add remote `<url>` and push `master` from `Aurion\`. Do not rebase, amend, or force-push anything. Then create `..\aurion_dirty_backup_<date>.zip` containing the worktree's modified+untracked files (`git status --porcelain` list) and tell Radek to move it off-disk. If push fails on size, report the error verbatim — do not start deleting history."

### Move 2 — Five real humans play the game within 7 days

**Why:** 700+ versions of iteration have produced exactly **one** piece of real user data ever — a single tester's "generic clone" verdict — and that one data point redirected months of work (dead-map fixes, density, factions). The information value of the next five humans dwarfs any feature. Everything needed already exists and is test-guarded: tester brief (`reports/playtests/GIVE_TO_FRIENDS.md`), 15-minute protocol (`HUMAN_PLAYTEST_15MIN_V669.md`), readiness gate (`tools.phase_b_readiness_gate_v1` → READY), ops doc (`docs/ops/LIVE_BETA_OPS.md`), security gate (`tools.public_surface_exposure_gate_v1`). The packet has been "awaiting real testers" since v666 (2026-06-25). This is a courage gate, not an engineering gate.

**Steps:**
1. Model: run `python -m tools.run_dev_tests_v1` + `python -m tools.phase_b_readiness_gate_v1`; fix nothing new — this is a go/no-go read.
2. Radek + model: start the stack for external access per `docs/ops/LIVE_BETA_OPS.md` (tunnel — `RUN_TUNNEL_TRUTH.sh` pattern — or LAN for in-person sessions). **Owner-gated: Radek starts the tunnel.**
3. Model: run `python -m tools.public_surface_exposure_gate_v1 --base <url>` against the live URL before anyone gets the link.
4. Radek: personally message 5 Czech friends (template exists in GIVE_TO_FRIENDS.md). In-person > remote — you see where they get stuck.
5. During sessions: **observe only.** Notes per the 15-min protocol: first confusion, first delight, where they stopped, would they return tomorrow.
6. Model: compile the five sessions into `reports/playtests/HUMAN_PLAYTEST_5P_<date>.md` + a triage doc ranking the top 5 blockers by "how many of the 5 testers hit it".

**Done looks like:** 5 completed session records + one triage doc + an explicit keep/kill decision on each confusion point. Bonus signal worth gold: does *anyone* log in again the next day unprompted?

**Brief for the executing model:** "Prepare and verify the playtest stack (steps 1, 3, 6). Do not fix bugs mid-playtest week unless a tester is hard-blocked from completing the first 10 minutes; log everything else. Do not start the tunnel yourself — that is Radek's action. After sessions, produce the triage doc; propose fixes as ranked next steps, implement nothing until Radek picks."

### Move 3 — Freeze and land the working tree (this week, ~1 day of model time)

**Why:** the worktree currently carries ~150 modified + ~90 untracked files spanning at least four workstreams (D2 hero gear "do not commit yet", owner stashes `.c8*_owner_stash/`, `.d1*.bak` snapshots, v708 UI work). Every commit pays a hunk-filtering tax; a single careless command could destroy unrecoverable work; and WIP this size is why sessions start with archaeology. Solo + agents means WIP is pure inventory — it earns nothing until landed.

**Steps (after Move 1's backup exists):**
1. Model: enumerate workstreams from `git status` + `.agents/fable/STATE.md`; present Radek a one-screen table: stream → land / park on branch / discard.
2. For each **land**: vertical-slice commits per the `aurion-slice-commit` skill, dev lane green between slices.
3. For each **park**: `git checkout -b wip/<stream>` → commit everything belonging to it there → back to master. Parked ≠ lost; it's named and pushed.
4. For each **discard** (only with Radek's explicit per-item yes): delete `.bak`/stash files — they're in the Move 1 zip.
5. Update `.agents/fable/STATE.md` to the new truth; push.

**Done looks like:** `git status` on master is clean (or ≤5 intentional files); every stream is a named branch or a landed commit; STATE.md matches reality; origin has everything.

**Brief for the executing model:** "Never `git add -A`, never stash/clean/reset (see CLAUDE.md §5.1). Produce the triage table first and stop for Radek's land/park/discard decision per stream. Execute only his choices. D2 hero gear goes to `wip/d2-hero-gear` unless he says otherwise — STATE.md's 'do not commit yet' means *to master*, a wip branch is fine."

### Move 4 — Studio: one paying customer in 14 days, or freeze it

**Why:** Studio is the only near-term revenue path, the money-path is proven end-to-end locally (`/intake`→`/pay`→verified bundle), prices exist — and the last 16 commits built *more supply* (approval queues, n8n bridges) for *zero demand*. A product with a priced catalog and no attempted sale is not a business, it's a hobby with an invoice template. This move converts it to a cheap, honest experiment with a pre-committed exit.

**Steps:**
1. Pick ONE offer: **Client Intake Agent ($149)** — it's deterministic (no AI-key dependency), audited, human-review-gated, and it solves a pain (lead qualification) that Czech freelancers/small agencies actually have. Custom AI ($199) is the backup offer.
2. **Owner-gated (~30 min):** Radek creates Stripe account keys, sandbox → one live test payment. The adapter code exists (`studio/payments/`); the model wires config, Radek holds secrets.
3. Model: one landing page (existing `studio/ui/` is fine served via tunnel) + a 5-sentence Czech outreach message: what it does, price, 48h delivery, human-reviewed, demo free.
4. Radek: send it to 20 real contacts (freelancers, agencies, the local dev community). Not ads — DMs.
5. Deliver the first order **manually** end-to-end, even if the automation could. Watch where the customer struggles.
6. Decision on day 14, pre-committed: ≥1 paid order → keep going, next 20 DMs. Zero orders AND zero serious conversations → **freeze Studio feature work** (tests stay green, no new commits), full focus to the game. Write the freeze note in `.agents/fable/STUDIO_STATE.md` with the date and the re-open condition.

**Done looks like:** either a Stripe receipt from a stranger, or a dated freeze note. Both outcomes are wins — the loss condition is another month of building.

**Brief for the executing model:** "You may build: config wiring, the landing copy (Czech), the outreach draft, the delivery bundle. You may not: touch Stripe secrets, send outreach, or claim the product does live-AI work when it runs the deterministic scaffold (truth-in-advertising guard exists: `test_studio_ai_mode_badge_v1`). If day 14 arrives with zero orders, your job is to write the freeze note, not to propose one more feature that will surely fix it."

### Move 5 — Cut the gate pyramid to ~6 canonical gates (after Moves 1+3, ~2 model-days)

**Why:** 41 gate tools + their `RUN_*.cmd` + their guard tests exist to protect releases that never happen, and each one taxes every future change (sprawl is test-locked; the map and safe order are already written in `docs/SPRAWL_CLEANUP.md`). This is deferred until backup + clean tree because it's bulk deletion in a repo where tests assert files exist.

**Steps:** follow `docs/SPRAWL_CLEANUP.md`'s recommended order exactly: (1) detach `ci_quick.py` + `auto_closed_alpha_candidate_v1` from the bot lane, then cut the bot lane; (2) cut one-off UI repair gates; (3) cut `opus_4_8` master gate; (4) consolidate the overlapping alpha/beta aggregators into one `release_gate`. Each cut = one vertical slice (tool + RUN cmd + test), `grep -rl "from tools.<x>"` must return empty first, `pytest -k <key>` collects 0 after, dev lane green.

**Keep forever:** `run_dev_tests_v1`, `release_candidate_gate_v1`, `game_selfcheck`, `play_html_golden_loop_gate_v1` (+ browser variant), `depth_loop_causal_gate_v1`. **Never touch** behavior/contract tests of core/studio/game.

**Done looks like:** `tools/` gate count down from 41 to ≤10; root `RUN_*.cmd` count visibly down; dev lane + rc green; one commit per cut, all pushed.

**Brief for the executing model:** "Read `docs/SPRAWL_CLEANUP.md` first and follow its cut order. One vertical slice per commit. If a grep shows any importer, skip that cut and record why. If you feel the urge to 'also tidy' anything not on the list, stop — CLAUDE.md §5.3."

---

## The three things to stop doing

### Stop 1 — Stop building new game systems before anyone has played the existing ones

The last 72 hours of game work added tier-2 dungeons, legendary/mythic drops, hero-gear combat, and squad gear — on top of ~15 systems already wired with no player-facing UI. Meanwhile the total number of humans who have ever played AURION is approximately one, and that single data point ("the world feels dead") was worth more than any system shipped before it: it redirected the whole roadmap toward map density and NPC camps, which demonstrably improved the game.

The economics: every system built pre-validation has a low probability of surviving first contact — but in *this* repo it never really dies, because it arrives with guard tests, gates, and contracts that make removal a project in itself (see `docs/SPRAWL_CLEANUP.md`'s conclusion: clean leaves don't exist). So speculative depth isn't just possibly-wasted effort; it's negative-value inventory that permanently raises the cost of every future change. And it crowds out the one activity with guaranteed information value: watching a human play.

The replacement rule is mechanical enough for any model to enforce: **new system work requires a named playtest finding as its justification line in the commit.** No finding, no system. Depth resumes the day Move 2 produces its triage doc — and then it will be aimed, not guessed.

### Stop 2 — Stop manufacturing proof machinery as the default work product

Forty-one gates in an aggregator pyramid, thirty-three agent report documents, PASS-×3 ceremonies, self-play audit reports — protecting software with zero users. Verification exists to protect value that someone depends on; with no external users, the marginal gate protects nothing, yet costs forever (it's test-locked the moment it lands, per the sprawl analysis).

The deeper problem is psychological, and it's worth saying plainly: gates are the perfect procrastination for a rigorous engineer, because they *feel* like shipping. A `DEPTH_LOOP_CAUSAL_PASS ×3 identical` verdict delivers the sensation of a milestone while moving the product zero meters toward a user. The repo's own history shows the machine growing fastest exactly when the scary external steps (deploy, invite, charge) were nearest. The existing canonical set — dev lane, rc gate, selfcheck, golden loop, one depth gate — already catches real regressions; that's what a 10x bigger team would keep.

The replacement rule: **a new gate may be created only in response to a regression that hurt a real external user or a real customer order.** Until such users exist, the answer to "should I write a gate for this" is a unit test or nothing.

### Stop 3 — Stop starting product #3 while products #1 and #2 are unlaunched

July 5–6: sixteen commits building an agent-service platform — approval queues, operator workspaces, n8n webhook bridges. This is a third product, started while the game has never been deployed and the Studio has never charged a card. The DAO/P2E ambitions waiting in the wings are product #4.

Three reasons this is the most expensive habit of the three. First, capacity: you are one person; the constraint on *all* of these products is the same non-parallelizable set of owner actions (one deploy, one Stripe account, one outreach push), so a new product adds zero throughput — it only splits attention. Second, compounding cost: each product multiplies the guard-test estate, the doc-truth surface, and the dirty-tree WIP that Moves 3 and 5 now have to pay down. Third — and this is the pattern the git log actually shows — the new product functions as an escape hatch: each time an existing product reaches the moment where it must face reality (v666 playtest packet ready → depth systems instead; money-path proven → automation platform instead), a new build begins. The new thing is always more fun than the scary thing, and the scary thing is always the one that pays.

The replacement rule, pre-committed so future-you can't renegotiate: **no new product, platform, or major system until one existing product has 5 external users (game) or 1 paying customer (Studio).** The agent-service work already committed is fine — it's landed, tested, and parked. It just doesn't get another commit until the rule is satisfied.

---

## Operating cadence (so this survives contact with next week)

- `.agents/fable/STATE.md` gets one line at the top: **"Priority this week: Move N."** Any session that isn't executing that move must say why before doing anything else.
- Moves 1 → 2 → 3 are this week. Move 4 starts the moment Radek has Stripe keys. Move 5 fills model-idle time after 1+3.
- Re-audit in 30 days: the only three numbers that matter are **external players, returning players, paid orders**. Everything else in this repo is already excellent.
