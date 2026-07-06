# V15 Next Steps

Recommended V16: `REPORT_REPLAY_DISCOVERABILITY_AUTOPLAYER`.

Goal: prove that after a longer progression run, the player can find the latest report/replay/proof surfaces without reading code or operator docs.

Suggested scope:

1. Extend the robot proof to collect report URLs and replay/proof evidence.
2. Add a browserless UI contract for Reports visibility after action chains.
3. Add a player-facing evidence summary: "what happened, why it mattered, what to do next".
4. Add regression severity mapping:
   - P0: report/proof missing after action,
   - P1: next hint missing,
   - P2: copy generic or report hard to discover.
5. Keep service.py/tick_runner.py growth blocked unless a narrow API projection fix is required.

Still out of scope:

- token,
- NFT,
- DAO treasury,
- monetization,
- new daemons,
- Core rewrite,
- new large mechanics.
