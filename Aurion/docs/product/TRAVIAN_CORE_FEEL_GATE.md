# Travian Core Feel Gate

Aurion is not measured against Travian by feature count. It is measured by **first-minute clarity**.

## PASS means

A new player can understand this without external docs:

```text
I own a village.
These are my resources.
These are my fields.
This is my current task.
This button has a cost and a time.
A queue is running.
A report explains what happened.
The next action is obvious.
One primary CTA is visible at a time.
```

## P0 blockers

| ID | Blocker | File area | v706 status |
|----|---------|-----------|-------------|
| TCF-P0-1 | Victory overlay must never show on defeat | `aurion_web/js/shell.js` | fixed — feed-driven Victory only |
| TCF-P0-2 | Only one primary CTA visible | shell, `next_action_chip.js` | fixed — overlay hides competing CTAs |
| TCF-P0-3 | Fields/Village toggle compact, not scene object | `village.js`, `play-travian-ui.css` | fixed — `village-view-dock` |
| TCF-P0-4 | Reports must not use “proof/verifiable traces” as player copy | `reports.js`, `i18n/en.js` | fixed |
| TCF-P0-5 | Map must not stay blank spinner | `world.js`, `play-scene.css` | fixed — skeleton grid |
| TCF-P0-6 | Army locked until Barracks relevant | `army.js` | fixed — soft-lock |
| TCF-P0-7 | Field ring shows level/production clearly | `village.js` | fixed — badges + prod in label |
| TCF-P0-8 | One gold CTA only (no Build + Claim buttons) | `taskmaster_dock.js` | fixed v709 — claim as text link |
| TCF-P0-9 | Early HUD quiet (no hero/keys pills) | `coach.js`, `expedition.js` | fixed v709 — `shouldShowKingdomMeta` gate |
| TCF-P0-10 | Build queue vs time honest for quick/build | `taskmaster_dock.js`, `build_queue_dock.js` | fixed v709 — estimate label + instant hint |

## Current verdict

```text
TRAVIAN_CORE_FEEL_PASS
```

**Reason:** v708 — VS1 combat-first loop credible (build→train→scout→raid→report); day-7 UI surfaces wired. **PASS = autoplayer + solo audit**, not full Travian parity (alliance forum, CP multi-village, battle sim still deferred).

**Previous state:** `TRAVIAN_CORE_FEEL_NEEDS_POLISH` (v709 P0 code); `TRAVIAN_CORE_FEEL_BLOCKED` pre-v706.

## How to verify

```powershell
python -m tools.run_dev_tests_v1
python -m tools.play_ui_screenshot_audit_v1
```

Manual: restart launcher → new guest → `play.html?v=v708` → Ctrl+F5 → run first-hour loop in English only.

See [operations/PLAYTEST.md](../operations/PLAYTEST.md) restart checklist.
