# Tests helper lane

This lane consolidates test-side networking helpers so the suite stays:
- deterministic
- Windows-friendly
- free of `time.sleep` and retry jitter

## Shared helpers

- `tests/_helpers/http_client.py`
  - `http_request(host, port, method, path, ...) -> (status, raw_bytes, headers)`
  - `http_json(...) -> (status, obj, headers)`
  - `http_text(...) -> (status, text, headers)`
  - URL variants: `http_json_url(...)`, `http_text_url(...)`

- `tests/_helpers/game_api_server.py`
  - `start_game_api_server(cfg, host=..., port=...)` context manager.

## Rules

1. API tests must use `http_client` helpers (no per-file `urllib` and no per-file `_http_json`).
2. Tests must not use `time.sleep`. If a server needs warm-up, use `http_json_url(..., max_attempts=...)`.
3. If a test asserts "forbidden" behavior, catch the narrow domain error type (e.g. `AllianceError`, `MarketError`).
