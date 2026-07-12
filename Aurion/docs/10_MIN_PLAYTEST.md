# Aurion 10-Minute Playtest Path

Purpose: prove the core alpha loop before adding more systems.

## Tester path

1. Launch via `AURION.cmd play` — it opens `play.html`, the canonical player UI.
2. Start or continue a session.
3. Confirm resources are visible.
4. Open Village.
5. Perform one clear build/upgrade action.
6. Open Map.
7. Click a nearby tile.
8. Send one safe action: scout, raid, attack, expedition or dungeon, depending on what the UI offers.
9. Open Reports.
10. Open replay if a replay link exists.
11. Record the next action the UI recommends.

## Pass criteria

- No blank page.
- No console crash banner.
- No button silently does nothing.
- Every blocked action gives a reason.
- At least one visible state change happens within the session: queue, resources, report, replay, scanned tile, battle result or quest progress.

## Stop criteria

Stop the playtest and write a bug if the player cannot identify the next useful action within 60 seconds.

## Tester packet hand-off

Before giving the build to a friend tester, the operator may run:

```powershell
python -m tools.tester_packet_export_v1 --tester-id friend_001 --tick 0 --out-dir out
```

This creates a deterministic ZIP under `out/` with the current tester guide,
this checklist, the product scope lock, and a valid feedback JSON template.
The packet is an ops/support artifact only; it does not mutate game truth-state.

