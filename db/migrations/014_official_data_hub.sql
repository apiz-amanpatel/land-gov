-- Phase 9: Official real-data tables for Census 2011, India-WRIS/CGWB Groundwater, and NJDG Aggregate Pendency.
-- Zero PII in all tables. Idempotent migration.

CREATE TABLE IF NOT EXISTS census_2011_villages (
    id BIGSERIAL PRIMARY KEY,
    state_code VARCHAR(10) NOT NULL DEFAULT '23',
    district_code VARCHAR(10) NOT NULL DEFAULT '439',
    village_code VARCHAR(20) NOT NULL,
    village_name VARCHAR(160) NOT NULL,
    sub_district VARCHAR(120),
    households INTEGER,
    total_population INTEGER,
    cultivators INTEGER,
    agricultural_labourers INTEGER,
    level VARCHAR(20) NOT NULL DEFAULT 'VILLAGE',
    source VARCHAR(200) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (state_code, district_code, village_code, level)
);
CREATE INDEX IF NOT EXISTS idx_census_2011_name ON census_2011_villages (LOWER(village_name));

CREATE TABLE IF NOT EXISTS indore_groundwater_metrics (
    id BIGSERIAL PRIMARY KEY,
    district VARCHAR(80) NOT NULL DEFAULT 'Indore',
    block_name VARCHAR(120) NOT NULL,
    assessment_period VARCHAR(40) NOT NULL,
    station_count INTEGER,
    mean_water_level_m DOUBLE PRECISION,
    min_water_level_m DOUBLE PRECISION,
    max_water_level_m DOUBLE PRECISION,
    recharge_ham DOUBLE PRECISION,
    extraction_ham DOUBLE PRECISION,
    stage_of_extraction_pct DOUBLE PRECISION,
    category VARCHAR(40),
    source VARCHAR(240) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (district, block_name, assessment_period)
);

CREATE TABLE IF NOT EXISTS judicial_pendency_stats (
    id BIGSERIAL PRIMARY KEY,
    district VARCHAR(80) NOT NULL DEFAULT 'Indore',
    court_type VARCHAR(80) NOT NULL,
    case_category VARCHAR(80) NOT NULL,
    age_bucket VARCHAR(60) NOT NULL,
    pending_count INTEGER NOT NULL CHECK (pending_count >= 0),
    capture_date DATE NOT NULL,
    source_url TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (district, court_type, case_category, age_bucket, capture_date)
);
