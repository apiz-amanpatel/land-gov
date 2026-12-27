-- Phase 3: Repository Versioning, Tags, Spatial Coverage & Bilingual Summaries
-- Idempotent migration

ALTER TABLE documents
    ADD COLUMN IF NOT EXISTS tags TEXT[] NOT NULL DEFAULT '{}',
    ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS spatial_coverage GEOMETRY(Polygon, 4326),
    ADD COLUMN IF NOT EXISTS summary_en TEXT,
    ADD COLUMN IF NOT EXISTS summary_hi TEXT,
    ADD COLUMN IF NOT EXISTS data_source VARCHAR(128) NOT NULL DEFAULT 'Repository Upload',
    ADD COLUMN IF NOT EXISTS is_demo BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_documents_tags ON documents USING GIN (tags);
CREATE INDEX IF NOT EXISTS idx_documents_spatial ON documents USING GIST (spatial_coverage);

CREATE TABLE IF NOT EXISTS document_versions (
    version_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    doc_id UUID NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    change_note TEXT,
    object_key TEXT,
    created_by UUID REFERENCES users(user_id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (doc_id, version_number)
);
