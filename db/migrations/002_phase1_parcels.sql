-- Phase 1: Authentic Indore Cadastral Parcel Metadata & Village+Khasra Indexing
-- Idempotent migration (safe to run multiple times)

ALTER TABLE land_parcels
    ADD COLUMN IF NOT EXISTS khasra_number VARCHAR(64),
    ADD COLUMN IF NOT EXISTS data_source VARCHAR(128) NOT NULL DEFAULT 'DEMO BOUNDARY',
    ADD COLUMN IF NOT EXISTS verification_status VARCHAR(32) NOT NULL DEFAULT 'DEMO_BOUNDARY',
    ADD COLUMN IF NOT EXISTS is_demo BOOLEAN NOT NULL DEFAULT TRUE;

-- Backfill khasra_number from survey_number where missing
UPDATE land_parcels
SET khasra_number = COALESCE(khasra_number, survey_number)
WHERE khasra_number IS NULL;

-- Ensure seeded parcels A, B, C keep their exact values (DHI = 1.898) and are clearly marked DEMO BOUNDARY
UPDATE land_parcels
SET data_source = 'DEMO BOUNDARY',
    verification_status = CASE WHEN cadastral_verified THEN 'VERIFIED' ELSE 'DEMO_BOUNDARY' END,
    is_demo = TRUE
WHERE data_source IS NULL OR data_source = '';

CREATE INDEX IF NOT EXISTS idx_parcels_village_khasra
    ON land_parcels (LOWER(village), LOWER(khasra_number));
