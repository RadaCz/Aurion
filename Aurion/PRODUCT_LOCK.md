# Aurion Product Lock — Game-Only Closed Alpha

Status: active for this build.

Aurion current product is a small, stable, playable web/Telegram persistent village strategy. The project may keep Studio, DAO, ops and organism code in the repository, but the first player-facing product must stay focused on the 10-minute game loop.

## In scope

- Start game / continue session.
- Create or load one village.
- See resources, production and caps.
- Upgrade at least one building.
- Click map tiles and understand the result.
- Attack, raid, scout, expedition, dungeon or other simple target action through an explicit CTA.
- Receive a report and, when available, a replay link.
- See the next recommended action.
- Return later without losing the basic state.

## Out of scope for this locked alpha surface

- Token launch or investment promise.
- NFT sale or player earnings claim.
- DAO treasury control.
- Real-money economy.
- Public open server claim.
- Procedural AI autopatcher as player-facing feature.
- SaaS Studio public sale as the primary product.

## Product rule

New mechanics must not make `clients/game_api/service.py` or `game/mvp/tick_runner.py` larger. Add new route/command modules and keep the old monoliths as compatibility/dispatch surfaces only.

## Legal/product copy rule

Public-facing copy must describe Aurion as a persistent village strategy / map-based empire builder. Do not market it with third-party brand names or comparative clone wording.
