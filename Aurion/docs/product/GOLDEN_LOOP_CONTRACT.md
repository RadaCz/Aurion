# Golden Loop Contract

**Golden Loop is a proof, not the whole product.**

## Current loop

```text
spawn/found village
→ build farm
→ claim reward
→ build barracks
→ train unit
→ open map
→ scout/raid target
→ read report/replay
→ claim reward or continue
```

## What Golden Loop proves

- Backend commands work
- UI can drive them
- Feed/report exists
- Reward/next step can be surfaced
- Automated browser gates can click the path

## What Golden Loop does NOT prove

- Game feels like Travian
- Human understands the first screen
- Visual growth is satisfying
- Public release is ready
- Studio / Telegram / DAO are ready
- No victory/defeat UX contradictions (human eye required)

## Relationship to other terms

| Term | Level | Role |
|------|-------|------|
| **MVP Core Baseline** | Engine | FOUND_VILLAGE → BUILD → TRAIN → ATTACK → REPORT |
| **Golden Loop** | Automated path | Proves one player path end-to-end |
| **Vertical Slice 1 (VS1)** | Product | Wider 15–60 min experience — **current build target** |
| **Travian Core Feel** | UX quality | First-minute clarity gate on top of VS1 |

## Verdict labels (do not conflate)

| Label | Meaning |
|-------|---------|
| **Golden Loop Contract: PASS** | Pytest + browser gates green |
| **Golden Loop Human Feel: PARTIAL** | Screenshots/playtest show clarity gaps |
| **Travian Core Feel: NEEDS_POLISH** | P0 code fixed; human sign-off pending |

See [TRAVIAN_CORE_FEEL_GATE.md](TRAVIAN_CORE_FEEL_GATE.md) for UX blockers.
