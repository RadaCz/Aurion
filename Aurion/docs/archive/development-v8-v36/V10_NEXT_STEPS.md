# Aurion v10 — Next Steps

## What v10 locks in

v10 adds a deterministic tester packet flow so a closed-alpha friend can receive
one ZIP with the guide, 10-minute checklist, scope lock, and a valid structured
feedback template.

## Recommended next development order

1. Run the full Windows suite again and treat it as the next truth source.
2. Use `RUN_TESTER_PACKET.cmd friend_001 0` before sending the build to a real tester.
3. Collect one or more `alpha_feedback_v1` JSON reports and validate them with:

   ```powershell
   python tools/alpha_feedback_validate_v1.py
   ```

4. After the first real tester report, prioritize the first P0/P1/P2 confusion point.
5. Keep the next code changes player-facing only: disabled reasons, next-action copy,
   report/replay discoverability, and map/village guidance.
6. Do not begin token, NFT, DAO treasury, or open-public monetization work before
   the 10-minute loop is proven by external testers.

## Refactor discipline

`clients/game_api/service.py` and `game/mvp/tick_runner.py` are still legacy
monoliths. Do not rewrite them in bulk. New logic should be extracted into
small tools, contracts, route helpers, or handler modules with tests.
