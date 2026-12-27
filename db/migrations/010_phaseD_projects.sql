-- Phase D: PARIVESH Madhya Pradesh Environmental Approvals & Separate Construction Progress
-- Source: github.com/planemad/india-environmental-approvals (ODbL 1.0, attribute PARIVESH)
-- Idempotent migration

CREATE TABLE IF NOT EXISTS env_projects (
    proposal_id VARCHAR(64) PRIMARY KEY,
    proposal_number VARCHAR(120),
    project_name TEXT,
    sector VARCHAR(200),
    category VARCHAR(40),
    sub_district VARCHAR(120),
    district VARCHAR(120),
    state VARCHAR(80) NOT NULL DEFAULT 'MADHYA PRADESH',
    village VARCHAR(160),
    land_area_ha DOUBLE PRECISION,
    forest_area_ha DOUBLE PRECISION,
    cost_lakhs DOUBLE PRECISION,
    org_type VARCHAR(160),
    application_date DATE,
    grant_date DATE,
    raw_status VARCHAR(200),
    status VARCHAR(24) NOT NULL CHECK (status IN ('APPROVED', 'REJECTED', 'PENDING', 'TOR_ONLY', 'DELISTED_UNKNOWN')),
    location_geom GEOMETRY(POINT, 4326),
    location_precision VARCHAR(32) NOT NULL DEFAULT 'NONE',
    proposal_url TEXT,
    snapshot_date DATE NOT NULL,
    attribution TEXT NOT NULL DEFAULT 'PARIVESH (MoEFCC) via planemad/india-environmental-approvals',
    licence VARCHAR(64) NOT NULL DEFAULT 'ODbL 1.0',
    imported_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_env_projects_district_status
    ON env_projects (LOWER(district), status);
CREATE INDEX IF NOT EXISTS idx_env_projects_app_date
    ON env_projects (application_date);
CREATE INDEX IF NOT EXISTS idx_env_projects_geom
    ON env_projects USING GIST (location_geom);

-- Separate official construction progress source — environmental approval NEVER implies construction!
CREATE TABLE IF NOT EXISTS project_construction_progress (
    progress_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    proposal_id VARCHAR(64) NOT NULL REFERENCES env_projects(proposal_id) ON DELETE CASCADE,
    progress_status VARCHAR(24) NOT NULL CHECK (progress_status IN ('NOT_STARTED', 'ONGOING', 'COMPLETED', 'HALTED')),
    source_name VARCHAR(200) NOT NULL,
    source_date DATE NOT NULL,
    notes TEXT,
    verified_by UUID REFERENCES users(user_id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_proj_progress_proposal
    ON project_construction_progress (proposal_id, source_date DESC);
