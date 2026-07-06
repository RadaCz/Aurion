#!/bin/sh
# Aurion docker entrypoint — routes "game" / "studio" / "help" commands.
set -e

case "${1}" in
  game)
    # NOTE: run the `.service` module (the package has no __main__), and the
    # server's CLI flag is --workdir (not --work-root). --web-root serves the
    # Game web UI at "/" so the reverse proxy's /game/ route works.
    exec python -m clients.game_api.service \
        --workdir "${AURION_GAME_DATA_DIR:-/var/aurion/game}" \
        --host 0.0.0.0 \
        --port "${AURION_GAME_PORT:-8098}" \
        --web-root /app/clients/game_api/web_ui
    ;;
  studio)
    # NOTE: studio.http_api_cli takes the workdir as a POSITIONAL arg (no --work-root).
    exec python -m studio.http_api_cli \
        "${AURION_STUDIO_DATA_DIR:-/var/aurion/studio}" \
        --host 0.0.0.0 \
        --port "${AURION_STUDIO_PORT:-8099}"
    ;;
  *)
    echo "Aurion container entrypoint"
    echo ""
    echo "Usage: docker run aurion [game|studio]"
    echo ""
    echo "  game    — start Game API on port \$AURION_GAME_PORT (default 8098)"
    echo "  studio  — start Studio API on port \$AURION_STUDIO_PORT (default 8099)"
    echo ""
    echo "Required env vars for Stripe:"
    echo "  STRIPE_SECRET_KEY, STRIPE_PUBLISHABLE_KEY, STRIPE_WEBHOOK_SECRET"
    echo ""
    echo "Optional env vars for crypto payments:"
    echo "  CRYPTO_PAYMENT_NETWORK, CRYPTO_PAYMENT_ADDRESS, CRYPTO_PAYMENT_TOKEN"
    echo "  CRYPTO_PAYMENT_RPC_URL, CRYPTO_TOKEN_USD_RATE"
    exit 1
    ;;
esac
