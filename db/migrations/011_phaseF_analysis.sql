-- Phase F: Self-Service Analysis Workbench (Saved Analyses linked to Workspaces)
-- Idempotent migration

CREATE TABLE IF NOT EXISTS saved_analyses (
    analysis_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id UUID REFERENCES workspaces(workspace_id) ON DELETE SET NULL,
    owner_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    name VARCHAR(200) NOT NULL,
    source_filename VARCHAR(255) NOT NULL,
    file_format VARCHAR(16) NOT NULL CHECK (file_format IN ('CSV', 'GEOJSON')),
    profile JSONB NOT NULL,
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    summary_result JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_saved_analyses_owner
    ON saved_analyses (owner_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_saved_analyses_ws
    ON saved_analyses (workspace_id);
