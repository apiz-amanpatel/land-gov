-- Phase B: Public Portal Tables (Guideline Rates, Grievances & Parcel/Village Watches)
-- Idempotent migration

CREATE TABLE IF NOT EXISTS guideline_rates (
    rate_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    village VARCHAR(120) NOT NULL,
    land_use VARCHAR(40) NOT NULL,
    rate_per_sqm_inr NUMERIC(14, 2) NOT NULL CHECK (rate_per_sqm_inr > 0),
    stamp_duty_pct NUMERIC(5, 2) NOT NULL CHECK (stamp_duty_pct BETWEEN 0 AND 30),
    registration_fee_pct NUMERIC(5, 2) NOT NULL CHECK (registration_fee_pct BETWEEN 0 AND 15),
    effective_date DATE NOT NULL,
    source VARCHAR(200) NOT NULL,
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    uploaded_by UUID REFERENCES users(user_id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_guideline_rates_lookup
    ON guideline_rates (LOWER(village), UPPER(land_use), effective_date DESC);

CREATE TABLE IF NOT EXISTS public_grievances (
    grievance_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tracking_number VARCHAR(32) NOT NULL UNIQUE,
    request_type VARCHAR(24) NOT NULL CHECK (request_type IN ('CORRECTION', 'GRIEVANCE', 'AFFECTED_CHECK')),
    village VARCHAR(120) NOT NULL,
    khasra_number VARCHAR(64),
    ulpin VARCHAR(20),
    message TEXT NOT NULL,
    contact_hash CHAR(64),
    status VARCHAR(24) NOT NULL DEFAULT 'SUBMITTED' CHECK (status IN ('SUBMITTED', 'UNDER_REVIEW', 'RESOLVED', 'REJECTED')),
    resolution_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_grievances_tracking
    ON public_grievances (tracking_number);

CREATE TABLE IF NOT EXISTS parcel_watches (
    watch_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contact_hash CHAR(64) NOT NULL,
    target_type VARCHAR(16) NOT NULL CHECK (target_type IN ('PARCEL', 'VILLAGE')),
    target_id VARCHAR(120) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (contact_hash, target_type, target_id)
);
