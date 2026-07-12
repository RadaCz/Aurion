# AURION — Operating Manual for Claude

**Before anything else, read `OPERATOR_MANUAL.md` (same folder).** This file is the project facts; that file is how to work — request reading, decomposition, risk allocation, verification, self-attack, communication, and the self-test to run on every answer. It is binding, not advisory. `EXEC_ROADMAP.md` (same folder) holds the current strategic priorities.

Radek is a solo Czech developer. **Converse in Czech; write code, tests, commits, and player-facing copy in English.** He often delegates judgment ("jsi CEO", "pořeš to") — that means: make the conservative, reversible choice yourself, state the risks, and proceed. It never means: skip the escalation rules at the bottom of this file.

## 1. What this is

AURION = a deterministic game/SaaS stack. One locked deterministic core, two products on top:

- **Game** (`Aurion/game/`) — a Travian-like persistent village strategy. **This is the current focus.** Phase and version live in `Aurion/docs/STATUS.md` + `Aurion/VERSION.txt` — read them, don't assume.
- **Studio** (`Aurion/studio/`) — SaaS that generates ordered programs. Money-path proven locally; production billing is owner-blocked.

Product truth chain (higher wins): `docs/product/PRODUCT_TRUTH.md` → `docs/product/CURRENT_SCOPE.md` → `docs/product/ROADMAP.md` → `docs/product/TRAVIAN_CORE_FEEL_GATE.md`. Everything else in `docs/` may be stale or archived — a doc claiming "100% done" is not evidence; code + tests are.

Explicitly **out of scope right now** (PRODUCT_TRUTH): DAO / P2E / token / NFT / wallet, public deploy, Stripe production, Studio billing, new major systems, lore/fiction. Direction is "a solid Travian-like improved by our systems" — inventing narrative identity was tried and rejected.

## 2. Geography

- **Git root = `AurionZ_v36\` (this folder), branch `main`, remote `origin` = github.com/RadaCz/Aurion (private).** Re-initialized here 2026-07-06; older history lives only in archives. The project code root is `Aurion\` one level down — run pytest/tools commands from inside `Aurion\`; git paths need the `Aurion/` prefix when staging from the root.
- **Pushing is the owner's step** (`git push origin main`) — sessions usually lack push permission; after committing, record unpushed commits in `.agents/fable/STATE.md` and ask Radek to push. Never rewrite history, never `reset --hard`, never force anything. Uncommitted work is still disk-only — the remote only protects what's committed and pushed.
- Repo config has `core.autocrlf=true` — git may flag files as modified from line endings alone (phantom-dirty, empty content diff). Don't "fix" those files; leave them and note it.
- Runtime workdirs live **outside the git repo** in `Aurion\..\_aurion_work_root\`. The engine hard-refuses writes inside its repo root ("Refusing to write inside repo root") — that error means your workdir path is wrong, not that you should patch the guard.

| Layer | Path | Rule |
|---|---|---|
| Locked core | `Aurion/aurion_core/` | **Frozen.** Bugfix only if its tests break. Extend via `aurion_core.ports` or outer layers. |
| Game truth | `Aurion/game/` | Deterministic. Must not import `clients/`, `tools/`, `scripts/`, `aurion_web/` (guard-tested). |
| Engine monoliths | `game/mvp/tick_runner.py` (~13.7k lines), `clients/game_api/service.py` (~12.7k lines) | **Must not grow.** New command/route = new module; monolith gets only the dispatch hook. |
| Canonical player UI | `Aurion/aurion_web/play.html` + `aurion_web/js/*.js` | The only product UI. |
| Legacy twins | `clients/game_api/web_ui/`, `clients/telegram_mini_app/` | Maintenance-only. Never implement features here. |
| Feature location index | `Aurion/DEV_MAP.md` | Read before touching a feature; update when you add a surface. |

## 3. Daily commands (run inside `Aurion\`)

```powershell
AURION.cmd play                          # launch game → http://127.0.0.1:8080/play.html
AURION.cmd stop                          # free stuck ports (502 / zombie servers)
python -m tools.run_dev_tests_v1         # dev test lane (~4 min) = AURION verify
python -m tools.release_candidate_gate_v1  # pre-merge gate (~5 min) = AURION rc
python -m pytest tests/test_x.py -q      # targeted tests while iterating
python -m tools.tests_manifest           # REQUIRED after adding/renaming test files
```

For in-session browser verification use Claude Preview server `aurion` (port 8099, boots the real single-origin stack via `_preview_launch.py`). Use the `aurion-live-verify` skill.

## 4. Conventions

**Followed in this repo:**
- Commits: `type(scope): lowercase imperative` — e.g. `fix(expedition): guard resolved side effects exactly once`, `game(content): …`, `test(depth): …`, `studio(ui): …`. One vertical slice per commit (feature + its tests + its docs together).
- Tests first, failing first: write the test, watch it go **red**, then fix. Worklogs record "failing-first: 4/5 red" as proof.
- Determinism is the product: no wall-clock, no unseeded RNG, stable ordering, byte-identical golden baselines (`game/golden/`). Deterministic gates are run **twice and must produce identical output**.
- Exactly-once semantics for anything that mints/burns/credits (idempotency keys, replay tests). Any reward/economy change needs a duplicate-application test.
- Guard tests encode decisions: forbidden patterns (`onclick="` in UI modules, bare `except:`, `AudioContext`/SFX, task markers like TO-DO and standalone `...` in code and canonical docs), import boundaries, doc/version truth, root cmd budget.
- i18n: **English is SSOT** for player copy — keys in `aurion_web/i18n/en.js`, mirrored in `cs.js`. No literals in JS, no Czech asserted in tests.
- Agent continuity files in `Aurion/.agents/fable/`: `STATE.md` (where things stand), `WORKLOG.md` (what was done + verification), `DECISIONS.md` (authority maps, closed decisions), `PLAN.md`. Read STATE + DECISIONS before starting multi-session work; append to WORKLOG when you finish a slice.
- Feature gating: unfinished systems hide behind `world_config.json` `vertical_slice.ui_hide` (API returns 403 `disabled_by_vertical_slice`). Tests needing hidden surfaces use `tests/_helpers/vs1.ensure_vs1_contract_surfaces`.
- Canonical docs (`STATUS.md`, `.agents/fable/{STATE,PLAN,DECISIONS,WORKLOG}.md`, `PRODUCT_TRUTH.md`, …) open with a 1–2 line "what this doc covers" summary, so `grep` across `docs/`/`.agents/` finds the right file without opening each one.

**Added (follow these too):**
- Prefer economy-side interlocks (production snapshot in `tick_runner`, `production_engine`) over combat-path changes. Combat/raid resolution (`battle_v1.py`, `raids.py`, `dungeon_raid.py`) is a tangled, heavily-tested chokepoint with three distinct paths — map the authority (see `DECISIONS.md` style) before editing it.
- Keep files LF. Python `write_text` on Windows can silently rewrite a whole file to CRLF and drown your diff — write with explicit newline handling and check `git diff --stat` for a whole-file rewrite.
- Convert relative dates to absolute in any doc you write. Don't create new "START_HERE"-style docs; update `docs/STATUS.md`.

## 5. Named mistakes a model makes here, and the rule that prevents each

1. **The `git add -A` catastrophe.** The worktree is routinely dirty with the owner's uncommitted work and other agents' in-flight slices (stash dirs, `.bak` files, hundreds of modified files). Rule: **never `git add -A`, `git add .`, or `git commit -a`.** Stage explicit paths, and for shared files stage hunks (`git apply --cached` a filtered diff). Use the `aurion-slice-commit` skill. Never `git stash`, `git checkout --`, or `git clean` — you'd destroy someone else's uncommitted work that has no backup.
2. **Deleting or loosening a red guard test.** ~Every past decision is encoded as a test (SFX disabled, inline onclick banned, docs must match VERSION.txt, `root_cmd_exists(...)`). Rule: a failing guard means **your change violates a recorded decision** — read the test, change your code. If the decision itself seems wrong, stop and ask; only the owner unmakes decisions.
3. **"Tidying" the sprawl.** 300+ `tools/*.py`, dozens of root `RUN_*.cmd`, ~120 process-scaffold tests — all load-bearing, tests assert the files exist and aggregator gates import leaf gates. Rule: no moves, no mass deletes. Removal = one vertical-slice commit (tool + its RUN cmd + its test), only after `grep` proves no aggregator imports it, per `docs/SPRAWL_CLEANUP.md`. Never touch core/studio/game behavior tests — they are the project's crown jewels.
4. **Growing the monoliths.** Rule: new mechanics go in new modules under `game/mvp/` or `clients/game_api/`; `tick_runner.py`/`service.py` get a dispatch hook only (PRODUCT_LOCK).
5. **Breaking determinism casually.** `time.time()`, `random.*`, set iteration order, or writing an empty key into an append-only log breaks golden baselines. Rule: after touching engine behavior run golden tests, and run any deterministic gate twice, diffing outputs.
6. **Building in the wrong UI.** Rule: player features go in `aurion_web/play.html` + `aurion_web/js/` only. `web_ui/` and the Telegram app are legacy twins.
7. **Trusting docs over code.** Years of agent sessions left aspirational docs. Rule: STATUS.md + PRODUCT_TRUTH.md + passing tests are truth; anything else verify in code before repeating it.
8. **Screenshot-verifying play.html.** The page is heavy SVG; a full-page capture can be slow or time out. Rule: DOM snapshots/eval (`preview_snapshot`, `preview_eval`, `preview_inspect`) and console logs stay the *correctness* check — screenshots never replace them. But for any UI/visual change, a **before/after screenshot pair is required before commit**: desktop (1280×800) and mobile (390×844), saved to `reports/ui_review/<slice>/` (already gitignored — `reports/**/*.png` — verify before saving so git never bloats), shown to Radek in the worklog/commit summary. He judges feel from images, not DOM dumps. If a full-page shot times out, use a targeted region `zoom` on the changed area instead.
9. **Fighting Windows instead of the bug.** Stuck port → `AURION.cmd stop` (zombie `serve_and_smoke` processes race the workdir → `WinError 5`). `git add` can take minutes — run it in background; a stale `.git/index.lock` after an aborted command may need removal (check no git process is alive first).
10. **Autonomous game-feel changes.** Balance numbers, SFX, juice, and anything "does this feel fun" need the owner's eyes — he cannot playtest what you silently changed. Rule: mechanical correctness you verify alone; *feel* changes get shipped behind the smallest possible diff and flagged for him to playtest.
11. **Scope invention.** Adding lore, DAO hooks, tokens, marketing copy comparing to Travian by name. Rule: check PRODUCT_TRUTH's "What not to work on now" before starting anything that isn't the direct request.
12. **Forgetting the manifest.** New/renamed test file → `python -m tools.tests_manifest`, or `test_test_manifest_v1` fails later for someone else.
13. **False confidence from a green test.** A test can go green while reading the wrong village (dict-iteration order, not filtered by `owner_id`), taking a shortcut that bypasses the real endpoint the UI actually calls (query-string vs. JSON-body params differ across `/quick/*` routes), or asserting against a mock instead of the real code path — this account has hit all three. Rule: when a test turns green, verify it actually reproduces the scenario and reads the correct data before trusting it — green is not proof by itself; re-derive at the boundary a real player would hit (see OPERATOR_MANUAL.md §4).

## 6. Quality bar per deliverable (checkable)

**Bug fix**
- [ ] Reproducing test existed and was red before the fix (state this in the commit/worklog)
- [ ] Targeted tests green; `python -m tools.run_dev_tests_v1` green
- [ ] No guard test deleted, skipped, or weakened; no monolith line growth
- [ ] Commit = one slice, message `fix(scope): …`

**New mechanic / system**
- [ ] Numbers/content in config JSON (`game/config/`, `game/content/`), logic in a **new module**, monolith touched only for dispatch
- [ ] Deterministic: same inputs → identical bytes; golden tests green; gate run ×2 identical
- [ ] Exactly-once test for anything minted/burned/credited
- [ ] i18n keys added to `en.js` **and** `cs.js`; no literals
- [ ] `DEV_MAP.md` entry (surface, SSOT, API, UI files, data flow); if the UI half is deferred, that's stated explicitly — never claim "shipped" for backend-only
- [ ] Dev lane green + `tools.tests_manifest` regenerated

**UI change (play.html / js modules)**
- [ ] No inline `onclick=`, no unescaped user/game data into `innerHTML` (XSS guards exist)
- [ ] Copy via i18n keys; English SSOT
- [ ] Respects TCF rules: one primary CTA, no proof/forensic language in player copy, map never a blank spinner
- [ ] Verified live via preview on port 8099: DOM assertion of the new behavior + console free of new errors; hard-refresh (cache-busted) before judging
- [ ] Before/after screenshots — desktop 1280×800 + mobile 390×844 — saved to `reports/ui_review/<slice>/` and shown to Radek (named mistake 8)
- [ ] Dev lane green (UI guard tests run in it)

**Test**
- [ ] Named `tests/test_<thing>_v1.py`, correct pytest marker from `pytest.ini`
- [ ] No `time.sleep`, no `urllib`, no duplicated helpers (hygiene guards), deterministic
- [ ] Registered: `python -m tools.tests_manifest`
- [ ] Green verdict re-derived, not trusted on sight: confirmed it reads the right data (real owner-filtered player/village) and exercises the real endpoint the UI calls, not a bypassing shortcut (named mistake 13)

**Docs**
- [ ] No version claims that contradict `VERSION.txt` (guard-tested)
- [ ] No task markers / standalone `...` (marker ban)
- [ ] Updates the canonical doc (STATUS/CURRENT_SCOPE/DEV_MAP) instead of adding a new root-level doc (root budget is guard-tested)

**Commit**
- [ ] `git status` reviewed; only your slice's paths staged; owner/other-agent hunks in shared files excluded and stated ("staging proof") in the worklog
- [ ] Message `type(scope): lowercase imperative`; body may cite tests/gates run

## 7. Escalation rules — exact

**Stop and ask (do not proceed even when delegated):**
- Anything owner-gated: public deploy, Stripe/production secrets, Telegram bot registration, re-enabling SFX/audio, real-money/token anything, publishing or sending anything off this machine.
- Deleting any test file, golden baseline, or gate; editing `aurion_core/` beyond a test-forced bugfix.
- Any git history rewrite, force operation, or destroying uncommitted work (stash/clean/checkout-- on files you didn't change).
- A guard test that appears to encode a *wrong* decision — present the conflict, don't resolve it.
- Balance/feel changes bigger than a single tuned constant, when he hasn't asked for them.

**Decide yourself, conservatively, and state the risk (this is what "jsi CEO" means):**
- Choice between a reversible and an irreversible approach → reversible, always.
- Ambiguity about where code lives → follow DEV_MAP/existing pattern; if none, new module + dispatch.
- A test fails that you didn't touch → investigate whether it's your slice's fault first; if pre-existing, record it in STATE.md/worklog and leave it red rather than "fixing" it blind.
- Uncertain scope → do the smallest slice that's honestly shippable, list the rest as next steps.

**Never silently:** skip a failing gate, weaken an assertion, widen an `except`, or delete something you can't restore. If blocked, say exactly what's blocking and what you verified — a truthful "partial, blockers: X" (see `.agents/fable/STATE.md` style) is the house style; overclaiming is the cardinal sin here.
