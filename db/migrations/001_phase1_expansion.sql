-- Phase 1 additive schema expansion (idempotent)
-- Safe to run on an existing database without dropping or altering seeded tables.

CREATE TABLE IF NOT EXISTS parcel_ndvi_history (
    history_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    parcel_id UUID NOT NULL REFERENCES land_parcels(parcel_id) ON DELETE CASCADE,
    year INTEGER NOT NULL CHECK (year BETWEEN 2015 AND 2035),
    ndvi_mean DOUBLE PRECISION NOT NULL CHECK (ndvi_mean BETWEEN -1.0 AND 1.0),
    land_use VARCHAR(50) NOT NULL,
    circle_rate_inr_sqm NUMERIC(12, 2),
    UNIQUE (parcel_id, year)
);

CREATE INDEX IF NOT EXISTS idx_parcel_ndvi_year ON parcel_ndvi_history (year);
CREATE INDEX IF NOT EXISTS idx_parcel_ndvi_parcel ON parcel_ndvi_history (parcel_id);

CREATE TABLE IF NOT EXISTS spatial_layers (
    layer_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    layer_type VARCHAR(40) NOT NULL CHECK (
        layer_type IN ('VILLAGE_BOUNDARY', 'ROAD', 'CANAL', 'WATER_BODY', 'PUBLIC_FACILITY')
    ),
    name VARCHAR(255) NOT NULL,
    source VARCHAR(255) NOT NULL DEFAULT 'Mock',
    is_mock BOOLEAN NOT NULL DEFAULT TRUE,
    properties JSONB NOT NULL DEFAULT '{}'::jsonb,
    geometry GEOMETRY(Geometry, 4326) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_spatial_layers_geom ON spatial_layers USING GIST (geometry);
CREATE INDEX IF NOT EXISTS idx_spatial_layers_type ON spatial_layers (layer_type);

CREATE TABLE IF NOT EXISTS saved_scenarios (
    scenario_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    model VARCHAR(32) NOT NULL CHECK (model IN ('DHI', 'DIVERSION')),
    parameters JSONB NOT NULL,
    last_run_id UUID REFERENCES simulation_runs(run_id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_saved_scenarios_user ON saved_scenarios (user_id);

CREATE TABLE IF NOT EXISTS workspace_comments (
    comment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    ulpin VARCHAR(14),
    location GEOMETRY(Point, 4326),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_workspace_comments_ws ON workspace_comments (workspace_id);
CREATE INDEX IF NOT EXISTS idx_workspace_comments_loc ON workspace_comments USING GIST (location);

CREATE TABLE IF NOT EXISTS notifications (
    notification_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    link VARCHAR(512),
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_notifications_user_unread ON notifications (user_id, is_read);
