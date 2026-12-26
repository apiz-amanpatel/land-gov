CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE users (
    user_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN (
        'PUBLIC', 'RESEARCHER', 'POLICYMAKER', 'GOVT_OFFICIAL', 'INSTITUTE', 'INDUSTRY_EXPERT'
    )),
    is_admin BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE land_parcels (
    parcel_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    ulpin VARCHAR(14) NOT NULL UNIQUE CHECK (ulpin ~ '^[0-9]{14}$'),
    label VARCHAR(20),
    state_code VARCHAR(10) NOT NULL,
    district VARCHAR(100) NOT NULL,
    village VARCHAR(100) NOT NULL,
    survey_number VARCHAR(50) NOT NULL,
    land_use VARCHAR(30) NOT NULL,
    area_hectares NUMERIC(12, 4) NOT NULL CHECK (area_hectares > 0),
    owner_count INTEGER NOT NULL CHECK (owner_count >= 0),
    cadastral_verified BOOLEAN NOT NULL DEFAULT FALSE,
    ndvi_degradation DOUBLE PRECISION,
    dist_infra_km DOUBLE PRECISION CHECK (dist_infra_km >= 0),
    circle_rate_var_pct DOUBLE PRECISION,
    canal_irrigation DOUBLE PRECISION CHECK (canal_irrigation BETWEEN 0 AND 1),
    geometry GEOMETRY(Polygon, 4326) NOT NULL CHECK (ST_IsValid(geometry)),
    centroid GEOMETRY(Point, 4326) GENERATED ALWAYS AS (ST_Centroid(geometry)) STORED,
    dispute_flag BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_parcels_geom ON land_parcels USING GIST (geometry);
CREATE INDEX idx_parcels_centroid ON land_parcels USING GIST (centroid);

CREATE TABLE court_cases (
    case_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    parcel_id UUID NOT NULL REFERENCES land_parcels ON DELETE CASCADE,
    case_number VARCHAR(60) NOT NULL UNIQUE,
    court_name VARCHAR(150) NOT NULL,
    status VARCHAR(10) NOT NULL CHECK (status IN ('PENDING', 'DISPOSED')),
    filing_date DATE NOT NULL
);

CREATE INDEX idx_cases_parcel ON court_cases (parcel_id, status);

CREATE FUNCTION sync_dispute_flag() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    UPDATE land_parcels p
    SET dispute_flag = EXISTS (
        SELECT 1 FROM court_cases c
        WHERE c.parcel_id = p.parcel_id AND c.status = 'PENDING'
    )
    WHERE p.parcel_id IN (NEW.parcel_id, OLD.parcel_id);
    RETURN NULL;
END $$;

CREATE TRIGGER trg_cases_flag
AFTER INSERT OR UPDATE OR DELETE ON court_cases
FOR EACH ROW EXECUTE FUNCTION sync_dispute_flag();

CREATE TABLE documents (
    doc_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title VARCHAR(500) NOT NULL,
    doc_type VARCHAR(30) NOT NULL CHECK (doc_type IN (
        'LEGAL_ACT', 'POLICY_BRIEF', 'RESEARCH_PAPER', 'GAZETTE', 'CASE_LAW'
    )),
    source_url TEXT,
    object_key TEXT,
    publication_date DATE,
    is_public BOOLEAN NOT NULL DEFAULT FALSE,
    metadata JSONB NOT NULL DEFAULT '{}',
    embedding vector(1536),
    uploaded_by UUID REFERENCES users ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE document_chunks (
    chunk_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    doc_id UUID NOT NULL REFERENCES documents ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    section_ref VARCHAR(100),
    content TEXT NOT NULL,
    embedding vector(1536),
    embedding_model VARCHAR(60),
    UNIQUE (doc_id, chunk_index)
);

CREATE INDEX idx_documents_vec ON documents USING hnsw (embedding vector_cosine_ops);
CREATE INDEX idx_chunks_vec ON document_chunks USING hnsw (embedding vector_cosine_ops);

CREATE TABLE datasets (
    dataset_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(300) NOT NULL,
    source VARCHAR(255) NOT NULL,
    format VARCHAR(30) NOT NULL,
    object_key TEXT NOT NULL,
    sha256 CHAR(64) NOT NULL UNIQUE CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    parent_dataset_id UUID REFERENCES datasets,
    spatial_coverage GEOMETRY(Polygon, 4326),
    uploaded_by UUID REFERENCES users ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_datasets_geom ON datasets USING GIST (spatial_coverage);

CREATE TABLE workspaces (
    workspace_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(200) NOT NULL,
    description TEXT,
    owner_id UUID NOT NULL REFERENCES users ON DELETE CASCADE,
    bbox GEOMETRY(Polygon, 4326),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE workspace_members (
    workspace_id UUID REFERENCES workspaces ON DELETE CASCADE,
    user_id UUID REFERENCES users ON DELETE CASCADE,
    member_role VARCHAR(10) NOT NULL CHECK (member_role IN ('OWNER', 'EDITOR', 'VIEWER')),
    joined_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (workspace_id, user_id)
);

CREATE TABLE workspace_resources (
    resource_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id UUID NOT NULL REFERENCES workspaces ON DELETE CASCADE,
    resource_type VARCHAR(12) NOT NULL CHECK (resource_type IN ('DOCUMENT', 'DATASET', 'SIMULATION')),
    associated_id UUID NOT NULL,
    added_by UUID REFERENCES users ON DELETE SET NULL,
    added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (workspace_id, resource_type, associated_id)
);

CREATE TABLE simulation_runs (
    run_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES users ON DELETE SET NULL,
    workspace_id UUID REFERENCES workspaces ON DELETE SET NULL,
    model VARCHAR(20) NOT NULL CHECK (model IN ('DIVERSION', 'DHI')),
    status VARCHAR(10) NOT NULL DEFAULT 'QUEUED' CHECK (status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED')),
    parameters JSONB NOT NULL,
    result JSONB,
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ
);

CREATE TABLE run_parcels (
    run_id UUID REFERENCES simulation_runs ON DELETE CASCADE,
    parcel_id UUID REFERENCES land_parcels ON DELETE CASCADE,
    PRIMARY KEY (run_id, parcel_id)
);

CREATE TABLE api_integrations (
    api_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) NOT NULL UNIQUE,
    endpoint TEXT NOT NULL,
    auth_method VARCHAR(30) NOT NULL,
    status VARCHAR(10) NOT NULL DEFAULT 'MOCK' CHECK (status IN ('MOCK', 'ACTIVE', 'DISABLED')),
    last_sync_at TIMESTAMPTZ
);

CREATE TABLE audit_logs (
    log_id BIGSERIAL PRIMARY KEY,
    user_id UUID,
    action VARCHAR(80) NOT NULL,
    entity VARCHAR(80),
    entity_id TEXT,
    details JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE FUNCTION audit_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only';
END $$;

CREATE TRIGGER trg_audit_immutable
BEFORE UPDATE OR DELETE ON audit_logs
FOR EACH ROW EXECUTE FUNCTION audit_immutable();

-- DEMO SEED (mock). Change or disable these accounts before any public deployment.
INSERT INTO users (email, full_name, password_hash, role, is_admin)
SELECT e, n, crypt('Demo@12345', gen_salt('bf', 12)), r, a FROM (VALUES
    ('public@demo.in', 'Demo Public', 'PUBLIC', false),
    ('researcher@demo.in', 'Demo Researcher', 'RESEARCHER', false),
    ('policy@demo.in', 'Demo Policymaker', 'POLICYMAKER', false),
    ('official@demo.in', 'Demo Official', 'GOVT_OFFICIAL', false),
    ('institute@demo.in', 'Demo Institute', 'INSTITUTE', false),
    ('industry@demo.in', 'Demo Industry', 'INDUSTRY_EXPERT', false),
    ('admin@demo.in', 'Demo Admin', 'GOVT_OFFICIAL', true)
) v(e, n, r, a);

INSERT INTO land_parcels (
    ulpin, label, state_code, district, village, survey_number, land_use,
    area_hectares, owner_count, cadastral_verified, ndvi_degradation,
    dist_infra_km, circle_rate_var_pct, canal_irrigation, geometry
) VALUES
(
    '23000000000001', 'A', 'MP', 'Indore', 'Rau (mock)', '101/1', 'AGRICULTURAL',
    1.5, 4, true, 0.20, 2.0, 25, 0.4,
    ST_MakeEnvelope(75.800000, 22.640000, 75.801192, 22.641106, 4326)
),
(
    '23000000000002', 'B', 'MP', 'Indore', 'Rau (mock)', '101/2', 'AGRICULTURAL',
    1.0, 2, false, 0.10, 4.0, 10, 0.8,
    ST_MakeEnvelope(75.801500, 22.640000, 75.802473, 22.640903, 4326)
),
(
    '23000000000003', 'C', 'MP', 'Indore', 'Rau (mock)', '102', 'AGRICULTURAL',
    2.0, 1, true, 0.05, 6.0, 5, 0.9,
    ST_MakeEnvelope(75.803000, 22.640000, 75.804376, 22.641277, 4326)
);

INSERT INTO court_cases (parcel_id, case_number, court_name, status, filing_date)
SELECT p.parcel_id, v.num, 'Tehsil Revenue Court (mock)', v.st, v.d::date
FROM (VALUES
    ('23000000000001', 'MOCK/2024/001', 'PENDING', '2024-03-11'),
    ('23000000000001', 'MOCK/2025/014', 'PENDING', '2025-01-20'),
    ('23000000000002', 'MOCK/2022/007', 'DISPOSED', '2022-06-02'),
    ('23000000000003', 'MOCK/2025/090', 'PENDING', '2025-09-15')
) v(u, num, st, d)
JOIN land_parcels p ON p.ulpin = v.u;

INSERT INTO api_integrations (name, endpoint, auth_method) VALUES
    ('bhulekh-mock', 'http://mock.local/ror', 'API_KEY'),
    ('ecourts-mock', 'http://mock.local/cases', 'API_KEY'),
    ('bhuvan-mock', 'http://mock.local/ndvi', 'NONE');
