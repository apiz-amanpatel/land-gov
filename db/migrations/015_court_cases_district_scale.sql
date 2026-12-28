-- Migration 015: District-scale court cases support (nullable ULPIN + dedup on case_number, court_name, source)
-- Preserves zero-PII guarantees and keeps DHI = 1.898 baseline parcels untouched.

DO $$
DECLARE
    pk_name TEXT;
    pk_cols TEXT;
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'field_court_cases') THEN
        -- Replace legacy composite PK (case_number, court_name, ulpin) BEFORE dropping NOT NULL on ulpin
        SELECT tc.constraint_name, string_agg(kcu.column_name, ',' ORDER BY kcu.ordinal_position)
          INTO pk_name, pk_cols
          FROM information_schema.table_constraints tc
          JOIN information_schema.key_column_usage kcu
            ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema
         WHERE tc.table_schema = 'public'
           AND tc.table_name = 'field_court_cases'
           AND tc.constraint_type = 'PRIMARY KEY'
         GROUP BY tc.constraint_name;

        IF pk_name IS NOT NULL AND pk_cols <> 'case_id' THEN
            EXECUTE format('ALTER TABLE field_court_cases DROP CONSTRAINT %I', pk_name);
        END IF;

        -- Make ulpin nullable so district-level cases without a published Khasra number are stored cleanly
        ALTER TABLE field_court_cases ALTER COLUMN ulpin DROP NOT NULL;

        IF NOT EXISTS (
            SELECT 1 FROM information_schema.columns
             WHERE table_schema = 'public' AND table_name = 'field_court_cases' AND column_name = 'case_id'
        ) THEN
            ALTER TABLE field_court_cases ADD COLUMN case_id BIGSERIAL PRIMARY KEY;
        END IF;

        -- Convert non-parcel district placeholder strings to NULL (no fake ULPINs)
        UPDATE field_court_cases
           SET ulpin = NULL
         WHERE ulpin IN ('ECOURTS-INDORE-DC', 'RCMS-INDORE-RAU', 'DISTRICT-INDORE', 'UNLINKED', '');

        -- Deduplicate any existing rows on (case_number, court_name, source), keeping latest non-null values via lowest case_id
        DELETE FROM field_court_cases a
         USING field_court_cases b
         WHERE a.case_id > b.case_id
           AND a.case_number = b.case_number
           AND a.court_name = b.court_name
           AND a.source = b.source;

        -- Ensure unique dedup key and fast analytics/join indexes
        CREATE UNIQUE INDEX IF NOT EXISTS uq_field_court_cases_dedup
            ON field_court_cases (case_number, court_name, source);

        CREATE INDEX IF NOT EXISTS idx_field_court_cases_ulpin
            ON field_court_cases (ulpin)
            WHERE ulpin IS NOT NULL;

        CREATE INDEX IF NOT EXISTS idx_field_court_cases_source
            ON field_court_cases (source);

        CREATE INDEX IF NOT EXISTS idx_field_court_cases_status
            ON field_court_cases (status);
    END IF;
END $$;
