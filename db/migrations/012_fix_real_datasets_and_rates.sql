-- Phase 8.1: Real Datasets Provenance + Indicative Indore Guideline Rates (Rau, Bijalpur, Hukmakhedi, Rangwasa)
-- Idempotent migration (safe to run multiple times)

-- 1. Add is_demo flag to datasets so REAL datasets show REAL badges in /public/datasets
ALTER TABLE datasets
    ADD COLUMN IF NOT EXISTS is_demo BOOLEAN NOT NULL DEFAULT TRUE;

-- Mark clearly mock datasets as is_demo = TRUE
UPDATE datasets
SET is_demo = TRUE
WHERE LOWER(name) LIKE '%mock%'
   OR LOWER(source) LIKE '%mock%'
   OR LOWER(name) LIKE '%sample%';

-- Register REAL datasets shipped in data/ and synced from official/open portals
INSERT INTO datasets (name, source, format, sha256, is_demo)
SELECT v.name, v.source, v.format, v.sha256, FALSE
FROM (
    VALUES
        ('PARIVESH MP Environmental Clearances (Indore & MP)', 'MoEFCC PARIVESH via planemad (ODbL 1.0)', 'CSV', 'real-parivesh-mp-csv-odbl-v1'),
        ('Indore 35-Year Daily Climate Archive (1991-2025)', 'Open-Meteo ERA5 Reanalysis (CC BY 4.0)', 'CSV', 'real-open-meteo-indore-1991-2025'),
        ('NOAA ENSO Indices (ONI & Nino 3.4)', 'NOAA Physical Sciences Laboratory (Public Domain)', 'TXT', 'real-noaa-psl-oni-nino34'),
        ('Indore District Road, Canal & Facility Layers', 'OpenStreetMap Overpass API (ODbL 1.0)', 'GeoJSON', 'real-osm-indore-spatial-layers'),
        ('Indian Land Governance Research Corpus', 'OpenAlex Scholarly Works API (CC0 1.0)', 'JSON', 'real-openalex-indore-papers')
) AS v(name, source, format, sha256)
WHERE NOT EXISTS (
    SELECT 1 FROM datasets d WHERE d.name = v.name
);

-- 2. Seed indicative DEMO guideline rates for Indore villages (Rau, Bijalpur, Hukmakhedi, Rangwasa)
-- Clearly marked is_demo = TRUE so the Calculator works for Indore villages while remaining honest
-- and still returning "Rates are never invented" for unknown villages.
INSERT INTO guideline_rates (village, land_use, rate_per_sqm_inr, stamp_duty_pct, registration_fee_pct, effective_date, source, is_demo)
SELECT v.village, v.land_use, v.rate_per_sqm_inr, v.stamp_duty_pct, v.registration_fee_pct, v.effective_date::date, v.source, TRUE
FROM (
    VALUES
        ('Rau', 'AGRICULTURAL', 1800.00, 7.50, 3.00, '2026-04-01', 'Indicative MP IGR Demo Schedule (FY 2026-27 Prototype — Replace with official upload)'),
        ('Rau', 'RESIDENTIAL', 14500.00, 7.50, 3.00, '2026-04-01', 'Indicative MP IGR Demo Schedule (FY 2026-27 Prototype — Replace with official upload)'),
        ('Rau', 'COMMERCIAL', 26000.00, 7.50, 3.00, '2026-04-01', 'Indicative MP IGR Demo Schedule (FY 2026-27 Prototype — Replace with official upload)'),
        ('Rau', 'PERI_URBAN', 8500.00, 7.50, 3.00, '2026-04-01', 'Indicative MP IGR Demo Schedule (FY 2026-27 Prototype — Replace with official upload)'),
        ('Bijalpur', 'AGRICULTURAL', 2200.00, 7.50, 3.00, '2026-04-01', 'Indicative MP IGR Demo Schedule (FY 2026-27 Prototype — Replace with official upload)'),
        ('Bijalpur', 'RESIDENTIAL', 18500.00, 7.50, 3.00, '2026-04-01', 'Indicative MP IGR Demo Schedule (FY 2026-27 Prototype — Replace with official upload)'),
        ('Hukmakhedi', 'AGRICULTURAL', 1650.00, 7.50, 3.00, '2026-04-01', 'Indicative MP IGR Demo Schedule (FY 2026-27 Prototype — Replace with official upload)'),
        ('Rangwasa', 'AGRICULTURAL', 1550.00, 7.50, 3.00, '2026-04-01', 'Indicative MP IGR Demo Schedule (FY 2026-27 Prototype — Replace with official upload)')
) AS v(village, land_use, rate_per_sqm_inr, stamp_duty_pct, registration_fee_pct, effective_date, source)
WHERE NOT EXISTS (
    SELECT 1 FROM guideline_rates g
    WHERE LOWER(g.village) = LOWER(v.village)
      AND UPPER(g.land_use) = UPPER(v.land_use)
);

-- 3. Update PARIVESH Data Hub connector record count from live env_projects if populated
UPDATE data_hub_sources
SET record_count = COALESCE((SELECT COUNT(*) FROM env_projects WHERE LOWER(district) LIKE '%indore%'), 0),
    status = CASE
        WHEN EXISTS (SELECT 1 FROM env_projects WHERE LOWER(district) LIKE '%indore%') THEN 'SYNCED'
        ELSE status
    END,
    is_real_data = TRUE
WHERE source_key = 'parivesh_moefcc';
