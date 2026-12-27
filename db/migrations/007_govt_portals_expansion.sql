-- Phase 8+: Expanded Indian & MP Government Portals for Indore District Data Hub
-- Idempotent migration (safe to run multiple times)

INSERT INTO data_hub_sources (source_key, name, category, adapter_type, endpoint, licence, status, record_count, is_real_data, notes)
VALUES
    ('survey_of_india', 'Survey of India Online Maps (Indore Villages)', 'Official Administrative Boundaries', 'MANUAL_UPLOAD', 'https://onlinemaps.surveyofindia.gov.in/', 'National Geospatial Policy 2022 (Free Registration)', 'READY', 0, TRUE, 'Download official MP/Indore Village Boundary .gdb, convert to EPSG:4326 GeoJSON via QGIS/ogr2ogr, and import.'),
    ('parivesh_moefcc', 'PARIVESH (MoEFCC Clearances)', 'Environmental & Forest Clearances', 'MANUAL_UPLOAD', 'https://parivesh.nic.in/', 'MoEFCC Open Public Portal', 'SYNCED', 0, TRUE, 'Backed by data/parivesh_mp.csv powering survival_latest, outcome_screening, and anomaly_detector models.'),
    ('india_wris_cgwb', 'India-WRIS / CGWB Groundwater', 'Water & Agricultural Resilience', 'MANUAL_UPLOAD', 'https://indiawris.gov.in/wris/', 'Ministry of Jal Shakti Open Data', 'READY', 0, TRUE, 'Indore district groundwater level and block-level depletion records for agricultural viability modeling.'),
    ('lgd_india', 'Local Government Directory (LGD)', 'Official Village & Tehsil Codes', 'MANUAL_UPLOAD', 'https://lgdirectory.gov.in/', 'Ministry of Panchayati Raj (GODL)', 'READY', 0, TRUE, 'Canonical Indore district, tehsil, and village codes for cross-portal joins.'),
    ('mp_igr_sampada', 'MP IGR / Sampada (Collector Guidelines)', 'Circle Rates & Valuation', 'LINK_OUT_IMPORT', 'https://www.mpigr.gov.in/', 'MP Commercial Taxes Dept (Link-out & Manual CSV Import Only)', 'LINK_OUT_ONLY', 0, FALSE, 'Official Indore collector guideline circle rates. No scraping; import official CSV extracts per village.'),
    ('mp_rccms', 'MP RCCMS (Revenue Court Management)', 'Revenue Litigation', 'LINK_OUT_IMPORT', 'https://rcms.mp.gov.in/', 'MP Revenue Department (Link-out Only)', 'LINK_OUT_ONLY', 0, FALSE, 'Official revenue court case status lookup. Link-out only; no scraping or CAPTCHA bypass.'),
    ('njdg_ecourts', 'NJDG (National Judicial Data Grid)', 'District Court Backlog Benchmarks', 'LINK_OUT_IMPORT', 'https://njdg.ecourts.gov.in/njdg_v3/', 'e-Committee Supreme Court of India (Link-out Only)', 'LINK_OUT_ONLY', 0, FALSE, 'District-level Indore civil/revenue pendency benchmarks. Link-out & aggregate CSV import only.')
ON CONFLICT (source_key) DO NOTHING;
