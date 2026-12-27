-- Phase C: Bhulekh-Style Land Records (Khasra/B-1), Maker-Checker & Append-Only History
-- Idempotent migration

CREATE TABLE IF NOT EXISTS land_record_entries (
    record_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    parcel_id UUID REFERENCES land_parcels(parcel_id) ON DELETE SET NULL,
    ulpin VARCHAR(20),
    village VARCHAR(120) NOT NULL,
    khasra_number VARCHAR(64) NOT NULL,
    khata_number VARCHAR(64),
    owner_count INTEGER NOT NULL DEFAULT 1 CHECK (owner_count >= 0),
    land_use VARCHAR(40) NOT NULL DEFAULT 'AGRICULTURAL',
    area_hectares NUMERIC(12, 4) NOT NULL CHECK (area_hectares > 0),
    mutation_status VARCHAR(24) NOT NULL DEFAULT 'NONE' CHECK (mutation_status IN ('NONE', 'PENDING', 'APPROVED', 'REJECTED')),
    mutation_note TEXT,
    diversion_status VARCHAR(24) NOT NULL DEFAULT 'AGRICULTURAL' CHECK (diversion_status IN ('AGRICULTURAL', 'APPLIED', 'DIVERTED', 'NA')),
    encumbrance_notes TEXT,
    revenue_court_status VARCHAR(24) NOT NULL DEFAULT 'CLEAR' CHECK (revenue_court_status IN ('CLEAR', 'PENDING', 'DISPOSED', 'STAY_ORDER')),
    land_revenue_dues_inr NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (land_revenue_dues_inr >= 0),
    source VARCHAR(200) NOT NULL,
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    workflow_status VARCHAR(24) NOT NULL DEFAULT 'PENDING_APPROVAL' CHECK (workflow_status IN ('DRAFT', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED')),
    maker_id UUID REFERENCES users(user_id) ON DELETE SET NULL,
    checker_id UUID REFERENCES users(user_id) ON DELETE SET NULL,
    reviewer_note TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_land_records_lookup
    ON land_record_entries (LOWER(village), LOWER(khasra_number), workflow_status);

CREATE TABLE IF NOT EXISTS land_record_history (
    history_id BIGSERIAL PRIMARY KEY,
    record_id UUID NOT NULL REFERENCES land_record_entries(record_id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    snapshot JSONB NOT NULL,
    approved_by UUID REFERENCES users(user_id) ON DELETE SET NULL,
    approved_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_land_record_history_rec
    ON land_record_history (record_id, version DESC);
