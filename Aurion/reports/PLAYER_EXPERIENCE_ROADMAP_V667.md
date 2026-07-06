# Player Experience Roadmap (v667+)

_Last updated: 2026-06-26 after full audit._

## Diagnosis — biggest problems (ordered)

| # | Problem | Evidence | Impact |
|---|---------|----------|--------|
| 1 | **Social pressure invisible** | `/api/game/leaderboard` + alliances exist; `play.html` had zero social UI | No rivalry, no "catch the leader" |
| 2 | **No 2–3h content arc** | 25 tutorial quests = flat checklist; autoplayer proves mechanics not fun | Mid-game drop-off |
| 3 | **Retention unvalidated** | Daily v2 + cliffhangers added; no human day-2 proof | Unknown "come back tomorrow" |
| 4 | **15 systems wired, 3 surfaced** | KNOWN_ISSUES: PvP/DAO/market/alliance UI missing | Engine ≠ game |
| 5 | **Sensory juice = 0** | No animation/SFX on victory, scout reveal | Feels like dashboard |
| 6 | **Coach + Situation duplicate** | Both push next step in Act I | Noise |

## What NOT to do

- Do not touch `tick_runner.py` truth paths without golden plan
- Do not add random loot / new economy systems
- Do not rewrite full UI — extend read layers + `play.html`

---

## Roadmap (stick to this order)

### ✅ DONE — Fun Sprint 1 (mechanics)
Scout flavor, target deck, raid choices, outcome cards, first-blood (flag), hero awaken.

### ✅ DONE — Presentation Sprint (first viewport)
Situation panel, 3 hunt cards, victory overlay, scout-first tempo.

### ✅ DONE — Session Flow (first 15 min arc)
`session_flow_v1`, flow rail Scout→Strike→Loot→Grow.

### ✅ DONE — Sprint A: Retention Surface
`retention_hooks_v1`, daily widget, cliffhangers, session summary modal.

### ✅ DONE — Sprint B: Social Surface
- `social_surface_v1` — rank, gap to leader, nearby rival, alliance tease
- `play.html` social strip
- Tests + status contract

### ✅ DONE — Sprint C: Content Arc (2–3h pacing)
- `content_arc_v1` — Act I/II/III from session + quest progress
- Act badge in UI; coach hidden when situation panel leads
- Quest rail stays truth — arc is presentation only

### ✅ DONE — Sprint D: Mid-game UI surfacing
- `midgame_surface_v1` — dungeon rumor (pinned in Reports), market NPC chip (Act II+), salvage/craft teaser (Act III+)
- `#midgameStrip` in play.html + pinned report card after first scout

### ✅ DONE — Sprint E: Alliance + season strip
- `alliance_season_surface_v1` — join CTA (after 2 raid wins), season headline + rank delta from ops snapshots
- `#seasonStrip` in play.html with one-click join
- `/api/game/season` extracted to `season_route.py` (removed duplicate handler)

### ✅ DONE — Sprint F: Juice pass
- Victory overlay pop + loot fly-in CSS animations
- Target card `scout-reveal` flip when intel known
- Optional WebAudio stinger (`aurion.sfx` localStorage, off when set to `"0"`)

### ✅ DONE — Sprint G: Validation gates
- `retention_hook_gate_v1` ✅
- `social_surface_gate_v1` — deterministic rank + rival + gap (seeded workdir)
- `content_arc_autoplayer_v1` — Act I→II within 200 player_flow steps
- Manual playtest packet v1 — social strip, act badge, day-2 return questions

### ⏳ Next (priorita podle product truth)
1. **Human playtest 3–5 lidí** — `reports/playtests/HUMAN_PLAYTEST_15MIN_V669.md`
2. **DAO drama loop** — ✅ seed + vote modal (`season_buff_vote_v1`, `dao_season_buff_loop_gate_v1`)
3. Route wave 3 — dev_balance/doctor duplicates
4. Factory soul — Studio order happy path (druhá vlna, až hra projde human gate)

---

## Success metrics (when to stop building)

1. New player sees **rank + rival** within 30s
2. Act I→II transition happens without quest checklist feeling
3. Day-2 daily claim path visible before logout
4. `AURION.cmd verify` + RC gate green after each sprint
