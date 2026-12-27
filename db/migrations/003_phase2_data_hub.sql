-- Phase 2: Data Hub Registry, Provenance & Indore Climate/Observation Tables
-- Idempotent migration

CREATE TABLE IF NOT EXISTS data_hub_sources (
    source_key VARCHAR(64) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    category VARCHAR(64) NOT NULL,
    adapter_type VARCHAR(32) NOT NULL, -- API_SYNC, WMS_LAYER, MANUAL_UPLOAD, LINK_OUT_IMPORT
    endpoint TEXT NOT NULL,
    licence VARCHAR(160) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'READY', -- READY, SYNCED, API_KEY_REQUIRED, UNAVAILABLE, LINK_OUT_ONLY
    record_count INTEGER NOT NULL DEFAULT 0,
    is_real_data BOOLEAN NOT NULL DEFAULT FALSE,
    last_sync_at TIMESTAMPTZ,
    notes TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS indore_climate_observations (
    obs_id BIGSERIAL PRIMARY KEY,
    district VARCHAR(64) NOT NULL DEFAULT 'Indore',
    observed_date DATE NOT NULL,
    temp_max_c NUMERIC(5, 2),
    temp_min_c NUMERIC(5, 2),
    precipitation_mm NUMERIC(7, 2),
    data_source VARCHAR(128) NOT NULL,
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (district, observed_date, data_source)
);

CREATE TABLE IF NOT EXISTS indore_research_papers (
    paper_id VARCHAR(128) PRIMARY KEY,
    title TEXT NOT NULL,
    publication_year INTEGER,
    authors TEXT,
    doi TEXT,
    landing_url TEXT,
    data_source VARCHAR(64) NOT NULL DEFAULT 'OpenAlex',
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO data_hub_sources (source_key, name, category, adapter_type, endpoint, licence, status, record_count, is_real_data, notes)
VALUES
    ('osm_indore', 'OpenStreetMap (Indore District)', 'Base & Infrastructure', 'API_SYNC', 'https://overpass-api.de/api/interpreter', 'ODbL 1.0 (OpenStreetMap Contributors)', 'READY', 0, TRUE, 'Roads, water bodies, buildings, and public facilities for Indore District.'),
    ('bhuvan_wms', 'ISRO Bhuvan WMS', 'Land Use & Degradation', 'WMS_LAYER', 'https://bhuvan-vec2.nrsc.gov.in/bhuvan/wms', 'NRSC / ISRO Bhuvan Open Data Policy', 'READY', 0, TRUE, 'OGC WMS raster overlay for LULC 50K and land degradation layers.'),
    ('data_gov_in', 'data.gov.in (OGD India)', 'Open Government Datasets', 'API_SYNC', 'https://api.data.gov.in/resource/', 'Government Open Data License - India (GODL)', 'API_KEY_REQUIRED', 0, TRUE, 'Set DATA_GOV_IN_API_KEY in .env to enable live resource sync.'),
    ('sentinel2_ndvi', 'Copernicus Sentinel-2 (NDVI)', 'Satellite Vegetation', 'API_SYNC', 'https://earth-search.aws.element84.com/v1/search', 'Copernicus Sentinel Data Terms (Free & Open)', 'READY', 0, TRUE, 'STAC metadata search for Sentinel-2 L2A scenes over Indore District.'),
    ('esa_worldcover', 'ESA WorldCover 10m', 'Land Cover', 'WMS_LAYER', 'https://services.terrascope.be/wms/v2', 'CC BY 4.0 (ESA WorldCover Consortium)', 'READY', 0, TRUE, '10m global land-cover WMS layer (WORLDCOVER_2021_MAP).'),
    ('open_meteo', 'Open-Meteo Climate Archive (Indore)', 'Climate & Rainfall', 'API_SYNC', 'https://archive-api.open-meteo.com/v1/archive', 'CC BY 4.0 (Open-Meteo / ERA5)', 'READY', 0, TRUE, 'Daily temperature and precipitation archive for Indore (22.7196, 75.8577).'),
    ('srtm_dem', 'SRTM 30m Elevation & Flood Risk', 'Terrain & Flood', 'API_SYNC', 'https://api.open-elevation.com/api/v1/lookup', 'NASA / USGS Public Domain', 'READY', 0, TRUE, 'Elevation sampling for Indore flood-prone terrain indicators.'),
    ('census_2011', 'Census 2011 (Indore Villages)', 'Demographics', 'MANUAL_UPLOAD', 'https://censusindia.gov.in/', 'Government Open Data License - India (GODL)', 'READY', 0, FALSE, 'Import official Indore village PCA CSV via Repository/Datasets.'),
    ('openalex', 'OpenAlex Research Papers', 'Academic Literature', 'API_SYNC', 'https://api.openalex.org/works', 'CC0 1.0 Public Domain', 'READY', 0, TRUE, 'Live scholarly works on Indian & Madhya Pradesh land governance.'),
    ('india_code_pdf', 'India Code Statutory PDFs', 'Legal Corpus', 'MANUAL_UPLOAD', 'https://www.indiacode.nic.in/', 'Public Statutory Text (India Code)', 'READY', 0, TRUE, 'Upload official PDFs (e.g., RFCTLARR 2013, MPLRC 1959) via Repository.'),
    ('mp_bhulekh', 'MP Bhulekh / WebGIS', 'Official Land Records', 'LINK_OUT_IMPORT', 'https://mpbhulekh.gov.in/', 'MP Revenue Dept (Link-out & Manual Import Only)', 'LINK_OUT_ONLY', 0, FALSE, 'No scraping or CAPTCHA bypass. Use parcel link-out or CSV/GeoJSON import.'),
    ('ecourts', 'eCourts India', 'Litigation Records', 'LINK_OUT_IMPORT', 'https://services.ecourts.gov.in/ecourtindia_v6/', 'e-Committee Supreme Court of India (Link-out Only)', 'LINK_OUT_ONLY', 0, FALSE, 'No scraping or login bypass. Use parcel link-out or authorized CSV import.')
ON CONFLICT (source_key) DO NOTHING;
