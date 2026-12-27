-- Real khasra fields, kept apart from the demo land_parcels table. No owner names.
CREATE TABLE IF NOT EXISTS cadastral_fields (
    field_id BIGSERIAL PRIMARY KEY,
    ulpin VARCHAR(20),
    khasra_no VARCHAR(80),
    village_code VARCHAR(12) NOT NULL,
    village VARCHAR(120) NOT NULL,
    tehsil VARCHAR(120) NOT NULL,
    land_cover_2016_19 VARCHAR(12),
    area_ha DOUBLE PRECISION,
    building_share_2023 DOUBLE PRECISION,
    pressure DOUBLE PRECISION,
    geometry GEOMETRY(Geometry, 4326) NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_fields_geom ON cadastral_fields USING GIST (geometry);
CREATE INDEX IF NOT EXISTS idx_fields_village ON cadastral_fields (village_code, khasra_no);
CREATE INDEX IF NOT EXISTS idx_fields_ulpin ON cadastral_fields (ulpin);

-- Filled only from records obtained officially (see docs/data_requests.md)
CREATE TABLE IF NOT EXISTS field_court_cases (
    case_number VARCHAR(80) NOT NULL,
    court_name VARCHAR(150) NOT NULL,
    ulpin VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL,
    filing_date DATE,
    outcome VARCHAR(120),
    source VARCHAR(200) NOT NULL,
    PRIMARY KEY (case_number, court_name, ulpin)
);
