# Data Privacy Note (Patch 780)

Short and honest, for the closed/open alpha.

- **Local demo only.** The build runs on localhost (Portal 7070, Studio 8080,
  Game 8098). Nothing is sent to a remote server by default.
- **No real payments.** Studio payments are stubbed (`local_marker` adapter).
  No card data, no money, no real billing.
- **No production user data.** Player state is stored in a local workdir as
  files. Reset it any time with `RUN_RESET_ALPHA_STATE.cmd`.
- **No tracking.** No analytics, no third-party scripts, no external fonts in the
  portal UI (CSP is `self`).
- **Proofs are local.** Export proofs and receipts are content-addressed files in
  `reports/` and the workdir; they contain game/order state, not personal data.

If a future build adds real payments or remote storage, this note must be updated
before that build ships.
