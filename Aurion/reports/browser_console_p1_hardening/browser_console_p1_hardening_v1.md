# Aurion Browser Console P1 Hardening Gate v1

Verdict: `BROWSER_CONSOLE_P1_HARDENED`
Score: `100` / 100

## Steps

- `PASS` **web_selbox_null_guard** — Web map selection uses null-safe #selBox guards. (+18)
- `PASS` **telegram_selbox_null_guard** — Telegram map selection keeps #selBox null-guard parity. (+12)
- `PASS` **health_endpoint_order** — Health polling probes /api/game/health then /api/health then legacy /health. (+18)
- `PASS` **health_legacy_fallback_only** — Legacy /health is present only after stable endpoints. (+10)
- `PASS` **web_asset_manifest_fallback** — Web UI fallback asset manifest exists. (+18)
- `PASS` **telegram_asset_manifest_fallback** — Telegram fallback asset manifest exists. (+8)
- `PASS` **manifest_shape** — Fallback manifests have the canonical minimal shape. (+8)
- `PASS` **known_console_noise_patterns_absent** — Known browser console P1/P2 patterns are absent in static UI sources. (+8)

## Friction points

- none
