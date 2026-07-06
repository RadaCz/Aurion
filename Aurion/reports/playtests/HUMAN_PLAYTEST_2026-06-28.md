# Human Playtest — 2026-06-28

**Session:** guest play loop, ~15 min  
**Verdict:** loop works; UI polish and advanced mechanics visibility need work.

## What felt weak

- **Visual polish:** village and map read as functional but flat — ghost plot labels cluttered the board, building sprites felt small, side rails ate too much desktop width.
- **Advanced mechanics hidden:** loot chain, season tick, gear roles, hero awaken, and solo rank were easy to miss without digging into Army / attention rail.
- **Reports:** raw strings like `ATTACK` and `Found Village` broke immersion vs localized HUD elsewhere.

## What worked

- **Quests:** quest rail and progression gave a clear “what next” during early session.
- **Raid modal / choices:** safe / full / greedy raid CTAs on map felt understandable once barracks + militia were ready.
- **Reports feed:** combat recap and loot toast landed after first NPC fight — player could see outcome without console.

## Follow-ups (IMPLEMENTATION_TODO v3)

| Area | Action |
|------|--------|
| Tests | Deselect legacy/longrun/ops/ui lanes (no 185 skip lines) |
| Visual | Ghost labels on hover, 64px sprites, terrain classes, 22% side rails |
| Mechanics | Identity strip, honest gear counts, gold Awaken CTA, i18n reports, Rank #1 solo |

## Gate commands

```powershell
cd Aurion
python -m tools.run_dev_tests_v1
python -m tools.tests_manifest
```
