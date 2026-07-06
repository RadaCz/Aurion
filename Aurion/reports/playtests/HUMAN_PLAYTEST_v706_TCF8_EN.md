# Human Playtest v706 — Travian Core Feel (TCF8)

**Goal:** Sign off `TRAVIAN_CORE_FEEL_PASS` before friend handoff or public tunnel beta.  
**Do not** tune code during the session — capture truth first.

## Prep (5 min)

```powershell
cd Aurion
AURION.cmd play
python -m tools.manual_playtest_packet_v1
```

Open a **clean browser profile**: `http://127.0.0.1:8080/play.html?v=v706&onboard=1` (Ctrl+F5).

Language: **EN only** for this cut (v706 SSOT).

## VS1 first-session script (2–4 hours target, 15 min minimum)

| Step | Action | Pass |
|------|--------|------|
| 1 | Guest boot → village visible | HUD tick + resources, no console errors |
| 2 | Build farm (Fields ring or taskmaster CTA) | Build queue + feedback |
| 3 | Train 3 militia | Troop count increases |
| 4 | Scout adjacent tile | Scout report in feed |
| 5 | Raid NPC camp | Battle report + replay accessible |
| 6 | Salvage + craft (Army tab) | One salvage/craft action completes |
| 7 | Dungeon tier 1 (if key visible) | Dungeon report readable |

## TCF8 Travian checklist (P0 player clarity)

| ID | Check | Pass when |
|----|-------|-----------|
| TCF-1 | Village ownership obvious | "I own a village" without docs |
| TCF-2 | Resources readable | Wood/clay/iron/food visible + ticking |
| TCF-3 | Fields vs interior | Field ring OR view toggle is clear |
| TCF-4 | Current task | Taskmaster shows one primary goal |
| TCF-5 | One gold CTA | No competing Build + Claim buttons |
| TCF-6 | Build queue honest | Time/cost label matches outcome |
| TCF-7 | Report explains fight | Player copy, not proof jargon |
| TCF-8 | Next action obvious | player_flow primary visible after raid |

## Surfaces to **ignore** in VS1 (hidden by design)

- Mafia / DAO / wallet / full research tree — 403 or hidden rails are expected.

## After session

1. Fill `reports/manual_playtest_packet/manual_playtest_answers_v706.json`
2. Run: `python -m tools.human_playtest_triage_v1 --answers reports/manual_playtest_packet/manual_playtest_answers_v706.json`
3. Fix **P0 only** before next wave.

## Verdict

| Verdict | When |
|---------|------|
| `TRAVIAN_CORE_FEEL_PASS` | All TCF-1..8 pass + fun rating ≥3/5 |
| `TRAVIAN_CORE_FEEL_NEEDS_POLISH` | No blockers, clarity gaps remain |
| `TRAVIAN_CORE_FEEL_BLOCKED` | Any P0 dead-end or silent reject |
