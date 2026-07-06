# V17 Next Steps

## Current state

V17 closes the next proof gap: reports/replays/proofs are not only generated as artifacts; they also have explicit UI homes.

The automated chain now covers:

1. first-session API proof,
2. first-session UI surface proof,
3. copy polish proof,
4. second-loop proof,
5. 30-minute progression proof,
6. report/replay/proof discoverability proof,
7. report journal UI contract proof.

## Recommended V18

`HUMAN_PLAYTEST_TRIAGE_GATE`

Goal: take the manual playtest packet and turn completed human notes into a deterministic triage artifact.

Planned shape:

- `tools/manual_playtest_triage_v1.py`
- validate filled manual notes or structured JSON,
- emit P0/P1/P2 regression ledger,
- separate human clarity findings from automated runtime failures,
- keep all Core/game truth layers unchanged.

## Still not recommended

Do not add yet:

- token,
- NFT,
- DAO treasury,
- real-money economy,
- new daemons,
- new large mechanics,
- service.py rewrite,
- tick_runner.py rewrite.

Next useful work is clarity/polish from an actual `/game/` pass, not a new system sprint.
