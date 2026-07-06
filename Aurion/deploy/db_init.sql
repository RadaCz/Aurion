-- ================================================================
-- Aurion — PostgreSQL schema (studio layer only)
-- Game state remains file-based (determinism contract).
-- Apply: psql -U aurion -d aurion_studio -f db_init.sql
-- ================================================================

-- Studio users & auth
CREATE TABLE IF NOT EXISTS users (
    user_id     TEXT        PRIMARY KEY,
    nick        TEXT        NOT NULL,
    email       TEXT        UNIQUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    invite_code TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    token       TEXT        PRIMARY KEY,
    user_id     TEXT        NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL DEFAULT (now() + INTERVAL '7 days')
);

-- Studio orders
CREATE TABLE IF NOT EXISTS orders (
    order_id       TEXT        PRIMARY KEY,
    user_id        TEXT        NOT NULL,
    product_id     TEXT        NOT NULL,
    status         TEXT        NOT NULL DEFAULT 'PENDING',
    amount_cents   INTEGER     NOT NULL DEFAULT 0,
    payment_method TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    metadata       JSONB
);

-- Referral system
CREATE TABLE IF NOT EXISTS referrals (
    code        TEXT        PRIMARY KEY,
    owner_id    TEXT        NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS referral_redemptions (
    id          SERIAL      PRIMARY KEY,
    code        TEXT        NOT NULL REFERENCES referrals(code),
    referrer_id TEXT        NOT NULL,
    referred_id TEXT        NOT NULL UNIQUE,
    reward_granted BOOLEAN  NOT NULL DEFAULT false,
    redeemed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Leaderboard snapshot (populated by studio export job)
CREATE TABLE IF NOT EXISTS leaderboard_snapshots (
    snapshot_id TEXT        PRIMARY KEY,
    captured_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    payload     JSONB       NOT NULL
);

-- Indices for common query paths
CREATE INDEX IF NOT EXISTS idx_sessions_user    ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires_at);
CREATE INDEX IF NOT EXISTS idx_orders_user      ON orders(user_id);
CREATE INDEX IF NOT EXISTS idx_orders_status    ON orders(status);
CREATE INDEX IF NOT EXISTS idx_orders_created   ON orders(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_referrals_owner  ON referrals(owner_id);

-- Auto-update orders.updated_at
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = now(); RETURN NEW; END;
$$;

DO $$ BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_trigger WHERE tgname = 'trg_orders_updated_at'
  ) THEN
    CREATE TRIGGER trg_orders_updated_at
      BEFORE UPDATE ON orders
      FOR EACH ROW EXECUTE FUNCTION set_updated_at();
  END IF;
END $$;
