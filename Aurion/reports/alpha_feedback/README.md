# Closed Alpha Feedback Intake (Patch 701)

Drop one JSON file per tester report into this directory. Each file must follow
the `alpha_feedback_v1` schema. Validate with:

```
python tools/alpha_feedback_validate_v1.py
```

## Schema

```json
{
  "schema": "alpha_feedback_v1",
  "tester": "friend_001",
  "area": "game | studio | portal | telegram | docs",
  "severity": "P0 | P1 | P2 | P3 | P4",
  "title": "Short summary of the problem",
  "steps": ["Open the portal", "Click Play Game", "Build a farm"],
  "expected": "Farm appears in the village panel",
  "actual": "Nothing happens, no error shown",
  "evidence": "optional — path to screenshot/log/report"
}
```

## Severity

| Level | Meaning |
|-------|---------|
| P0 | Crash / can't start / can't finish the demo |
| P1 | A main Game or Studio flow can't be completed |
| P2 | UI is confusing but the flow can still be finished |
| P3 | Text, polish, layout |
| P4 | Idea / suggestion |

## Hard rule

No bug may be just "it doesn't work". Every report must carry **area,
severity, steps, expected, actual**. The validator rejects anything missing
these fields.
