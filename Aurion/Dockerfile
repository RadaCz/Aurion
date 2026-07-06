# ============================================================
# Aurion — multi-service image
# Both game API (port 8098) and studio API (port 8099) run
# from the same image; the CMD is overridden per-service in
# docker-compose.yml.
#
# Build:   docker build -t aurion .
# Game:    docker run -p 8098:8098 -v /data/game:/var/aurion/game aurion game
# Studio:  docker run -p 8099:8099 -v /data/studio:/var/aurion/studio aurion studio
# ============================================================

# --- deps stage ---
FROM python:3.11-slim AS deps

WORKDIR /build

# Install system packages needed for compilation (cryptography, etc.)
RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc \
        libffi-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy only dependency manifests first so Docker layer-caches them.
COPY pyproject.toml requirements-dev.txt ./

# Install runtime deps (stripe, anthropic, requests, httpx are pulled from env).
# We pin a minimal set here; add stripe/anthropic when keys are configured.
RUN pip install --no-cache-dir \
        requests \
        httpx

# --- runtime stage ---
FROM python:3.11-slim AS runtime

# Non-root user for security
RUN useradd -m -u 1001 aurion

WORKDIR /app

# Copy installed packages from deps stage
COPY --from=deps /usr/local/lib/python3.11 /usr/local/lib/python3.11
COPY --from=deps /usr/local/bin /usr/local/bin

# Copy project source (respects .dockerignore)
COPY --chown=aurion:aurion . .

# Data directories mounted at runtime via volumes.
RUN mkdir -p /var/aurion/game /var/aurion/studio \
    && chown -R aurion:aurion /var/aurion

USER aurion

# Expose both service ports.
EXPOSE 8098 8099

# Default: show usage. Override with "game" or "studio" in docker-compose.
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["help"]
