-- Phase A: Honesty & Real Sensor Data Tables
-- Idempotent migration

-- 1. Strict error tracking & honest status column on data_hub_sources
ALTER TABLE data_hub_sources
    ADD COLUMN IF NOT EXISTS error_reason TEXT;

-- 2. Real Sentinel-2 L2A pixel-computed NDVI observations (scene date + cloud cover)
CREATE TABLE IF NOT EXISTS parcel_ndvi_observations (
    obs_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    parcel_id UUID REFERENCES land_parcels(parcel_id) ON DELETE CASCADE,
    village VARCHAR(120) NOT NULL,
    scene_id VARCHAR(160) NOT NULL,
    image_date DATE NOT NULL,
    cloud_cover_pct DOUBLE PRECISION,
    ndvi_mean DOUBLE PRECISION NOT NULL CHECK (ndvi_mean BETWEEN -1.0 AND 1.0),
    ndvi_min DOUBLE PRECISION CHECK (ndvi_min BETWEEN -1.0 AND 1.0),
    ndvi_max DOUBLE PRECISION CHECK (ndvi_max BETWEEN -1.0 AND 1.0),
    pixel_count INTEGER NOT NULL CHECK (pixel_count > 0),
    source VARCHAR(128) NOT NULL DEFAULT 'Copernicus Sentinel-2 L2A (Element84 STAC)',
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    computed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (village, scene_id)
);

CREATE INDEX IF NOT EXISTS idx_ndvi_obs_village_date
    ON parcel_ndvi_observations (LOWER(village), image_date DESC);

-- 3. Real SRTM / Copernicus DEM elevation metrics per parcel
CREATE TABLE IF NOT EXISTS parcel_elevation_metrics (
    parcel_id UUID PRIMARY KEY REFERENCES land_parcels(parcel_id) ON DELETE CASCADE,
    elevation_m DOUBLE PRECISION NOT NULL,
    flood_risk_band VARCHAR(16) NOT NULL CHECK (flood_risk_band IN ('LOW', 'MODERATE', 'HIGH')),
    source VARCHAR(128) NOT NULL DEFAULT 'Open-Meteo Elevation API (SRTM/Copernicus DEM 90m)',
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 4. Real data.gov.in synced records (populated only when API key + resource ID return rows)
CREATE TABLE IF NOT EXISTS data_gov_in_records (
    record_id BIGSERIAL PRIMARY KEY,
    resource_id VARCHAR(128) NOT NULL,
    payload JSONB NOT NULL,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_data_gov_in_resource
    ON data_gov_in_records (resource_id);

-- 5. Provenance labels on parcel_ndvi_history and court_cases
ALTER TABLE parcel_ndvi_history
    ADD COLUMN IF NOT EXISTS data_source VARCHAR(128) NOT NULL DEFAULT 'DEMO',
    ADD COLUMN IF NOT EXISTS is_demo BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE court_cases
    ADD COLUMN IF NOT EXISTS data_source VARCHAR(128) NOT NULL DEFAULT 'DEMO',
    ADD COLUMN IF NOT EXISTS is_demo BOOLEAN NOT NULL DEFAULT TRUE;

-- 6. Honesty reset: no source may stay SYNCED/REAL without backing rows in PostgreSQL
UPDATE data_hub_sources
SET status = 'API_KEY_REQUIRED',
    record_count = 0,
    error_reason = 'DATA_GOV_IN_API_KEY and DATA_GOV_IN_RESOURCE_ID are required in .env to fetch real data.'
WHERE source_key = 'data_gov_in'
  AND NOT EXISTS (SELECT 1 FROM data_gov_in_records);

UPDATE data_hub_sources
SET status = 'NOT_IMPLEMENTED',
    record_count = 0,
    error_reason = 'Sentinel-2 pixel NDVI has not been computed yet. Click Sync to read Red/NIR bands.'
WHERE source_key = 'sentinel2_ndvi'
  AND NOT EXISTS (SELECT 1 FROM parcel_ndvi_observations WHERE is_demo = FALSE);

UPDATE data_hub_sources
SET status = 'READY',
    record_count = 0,
    error_reason = NULL
WHERE source_key = 'srtm_dem'
  AND NOT EXISTS (SELECT 1 FROM parcel_elevation_metrics WHERE is_demo = FALSE);

UPDATE data_hub_sources
SET record_count = COALESCE((SELECT COUNT(*) FROM spatial_layers WHERE is_mock = FALSE), 0),
    status = CASE
        WHEN EXISTS (SELECT 1 FROM spatial_layers WHERE is_mock = FALSE) THEN 'SYNCED'
        ELSE 'READY'
    END,
    error_reason = NULL
WHERE source_key = 'osm_indore';

UPDATE data_hub_sources
SET status = 'FAILED',
    error_reason = COALESCE(error_reason, notes)
WHERE status = 'UNAVAILABLE';
