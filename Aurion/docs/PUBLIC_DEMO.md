# Public Demo: build & run (Windows)

## 1) Build distributable ZIP

From repo root:

- `RUN_BUILD_PUBLIC_DEMO_ZIP.cmd`

Output:
- `RELEASE/public_demo_latest.zip`

The ZIP is deterministic:
- stable file order
- fixed ZIP timestamps
- no tests/logs/tmp caches

## 2) Run demo locally

1. Unzip `public_demo_latest.zip` into a folder.
2. Run:
   - `START_AURION_SERVER.cmd`
3. Open the web UI:
   - `http://127.0.0.1:5000/`

## 3) Telegram Mini App local flow

1. Run the server.
2. Open `docs/root_md/OPEN_BETA_TELEGRAM_LOCALHOST.md` and follow the steps.

## 4) Verification (optional)

- Fast default lane (no longrun):
  - `pytest`

- Full including longrun:
  - `RUN_TESTS_ALL.cmd`
