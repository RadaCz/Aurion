# Aurion Public Game Prefix Asset Gate v1

Verdict: `PUBLIC_GAME_PREFIX_ASSETS_PASS`
Score: `100` / 100

## Steps

- `PASS` **stage_shell_relative_script** — index.html loads stage shell through a relative path for /game/ prefix safety. (+16)
- `PASS` **stage_shell_no_root_absolute_script** — index.html does not load the stage shell from root-absolute /ui/... . (+16)
- `PASS` **stage_shell_file_exists** — stage shell JS exists in the game web UI bundle. (+8)
- `PASS` **web_manifest_relative_fetch** — web UI fetches assets/generated/manifest.json relatively. (+14)
- `PASS` **telegram_manifest_relative_fetch** — Telegram/static UI keeps relative asset manifest fetch parity. (+8)
- `PASS` **no_root_absolute_manifest_fetch** — UI sources do not fetch /assets/generated/manifest.json from portal root. (+14)
- `PASS` **fallback_manifests_exist** — fallback manifests exist under game web UI and Telegram static paths. (+8)
- `PASS` **proxy_game_asset_route_contract** — /game/ui/... and /game/assets/... route to game backend after prefix strip. (+8)
- `PASS` **proxy_root_asset_route_known_portal** — root /ui/... and /assets/... are portal paths, so player UI must not depend on them. (+4)
- `PASS` **console_404_patterns_guarded** — Known ngrok/browser 404 causes are guarded statically. (+4)

## Friction points

- none
