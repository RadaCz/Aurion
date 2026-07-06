# V16 Next Steps

V16 proves the longer progression path has discoverable report/replay/proof artifacts.
The next safe layer is not monetization or new systems; it is better evidence quality and
player guidance around the same path.

## Recommended V17 — Report Journal UX Contract

Goal: verify that the UI exposes a readable report journal, not only filesystem artifacts.

Suggested scope:

1. Static UI contract for report journal surface.
2. Contract that latest action, build report, travel report, replay link, and proof export
   each have a visible UI home.
3. HTML evidence showing the path: action -> report -> replay/proof -> next choice.
4. P0/P1/P2 regression ledger when a report surface disappears.
5. Keep `service.py` and `tick_runner.py` unchanged unless an actual player-facing API
   contract requires a very small reviewed exception.

## Still out of scope

- token,
- NFT,
- DAO treasury,
- real-money economy,
- open beta claims,
- new background daemons,
- Core rewrite,
- large `service.py` or `tick_runner.py` refactor.
