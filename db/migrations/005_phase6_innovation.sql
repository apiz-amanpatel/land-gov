-- Phase 6: Innovation Portal (Hackathons, Grants, Pilot Projects & Competitions - Indore District)
-- Idempotent migration

CREATE TABLE IF NOT EXISTS innovation_programs (
    program_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title VARCHAR(200) NOT NULL,
    program_type VARCHAR(32) NOT NULL CHECK (program_type IN ('HACKATHON', 'GRANT', 'PILOT_PROJECT', 'COMPETITION')),
    description TEXT NOT NULL,
    funding_inr NUMERIC(14, 2) DEFAULT 0,
    status VARCHAR(24) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'REVIEWING', 'CLOSED')),
    village VARCHAR(100) NOT NULL DEFAULT 'Indore',
    pilot_geom GEOMETRY(Point, 4326),
    deadline DATE,
    is_demo BOOLEAN NOT NULL DEFAULT TRUE,
    created_by UUID REFERENCES users(user_id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_innovation_programs_geom ON innovation_programs USING GIST (pilot_geom);

CREATE TABLE IF NOT EXISTS innovation_applications (
    application_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    program_id UUID NOT NULL REFERENCES innovation_programs(program_id) ON DELETE CASCADE,
    applicant_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    team_name VARCHAR(150) NOT NULL,
    proposal_summary TEXT NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'SUBMITTED' CHECK (status IN ('SUBMITTED', 'UNDER_REVIEW', 'SHORTLISTED', 'AWARDED', 'REJECTED')),
    avg_score NUMERIC(5, 2),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS innovation_reviews (
    review_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    application_id UUID NOT NULL REFERENCES innovation_applications(application_id) ON DELETE CASCADE,
    reviewer_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    score INTEGER NOT NULL CHECK (score BETWEEN 0 AND 100),
    comments TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (application_id, reviewer_id)
);

-- Seed 3 Indore District demo innovation programs (clearly marked is_demo = TRUE)
INSERT INTO innovation_programs (title, program_type, description, funding_inr, status, village, pilot_geom, deadline, is_demo)
SELECT * FROM (VALUES
    (
        'Indore Smart Cadastral Digitization Hackathon',
        'HACKATHON',
        'Build automated topology-cleaning and Khasra-to-ULPIN reconciliation tools for Indore peri-urban village maps.',
        500000.00,
        'OPEN',
        'Rau',
        ST_SetSRID(ST_MakePoint(75.8080, 22.6360), 4326),
        DATE '2026-12-31',
        TRUE
    ),
    (
        'Rau-Bijalpura Agricultural Resilience Pilot Grant',
        'GRANT',
        'Applied research grant for Sentinel-2 NDVI monitoring and canal irrigation optimization across Rau and Bijalpura.',
        1500000.00,
        'OPEN',
        'Bijalpura',
        ST_SetSRID(ST_MakePoint(75.8260, 22.6520), 4326),
        DATE '2027-02-28',
        TRUE
    ),
    (
        'Hukmakhedi Corridor Dispute-Reduction Pilot',
        'PILOT_PROJECT',
        'Field pilot testing pre-acquisition legal screening and Hindi/English citizen notice summaries along proposed corridors.',
        2000000.00,
        'OPEN',
        'Hukmakhedi',
        ST_SetSRID(ST_MakePoint(75.8420, 22.6650), 4326),
        DATE '2027-03-31',
        TRUE
    )
) AS v(title, program_type, description, funding_inr, status, village, pilot_geom, deadline, is_demo)
WHERE NOT EXISTS (SELECT 1 FROM innovation_programs LIMIT 1);
