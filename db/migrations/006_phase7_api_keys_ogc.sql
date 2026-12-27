-- Phase 7: Scoped API Keys, Rate-Limit Metadata & Audit Hardening
-- Idempotent migration

CREATE TABLE IF NOT EXISTS api_keys (
    key_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    key_prefix VARCHAR(16) NOT NULL,
    key_hash CHAR(64) NOT NULL UNIQUE,
    scopes TEXT[] NOT NULL DEFAULT '{read:parcels,export:geojson}',
    rate_limit_per_min INTEGER NOT NULL DEFAULT 60 CHECK (rate_limit_per_min BETWEEN 5 AND 1000),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_api_keys_user ON api_keys (user_id);

-- Phase 7: Self-registration approval queue columns on users (existing users default APPROVED)
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS approval_status VARCHAR(20) NOT NULL DEFAULT 'APPROVED';
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS requested_role VARCHAR(20);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'users_approval_status_check'
    ) THEN
        ALTER TABLE users
            ADD CONSTRAINT users_approval_status_check
            CHECK (approval_status IN ('PENDING', 'APPROVED', 'REJECTED'));
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'users_requested_role_check'
    ) THEN
        ALTER TABLE users
            ADD CONSTRAINT users_requested_role_check
            CHECK (requested_role IS NULL OR requested_role IN ('PUBLIC', 'RESEARCHER', 'POLICYMAKER', 'GOVT_OFFICIAL', 'INSTITUTE', 'INDUSTRY_EXPERT'));
    END IF;
END $$;
