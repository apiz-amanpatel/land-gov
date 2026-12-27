# Indore District Real-Data Land Diversion ML Pipeline

This pipeline builds a real, verifiable **2020 -> 2025 Agricultural-to-Built-Up** training dataset for Indore District without inventing court cases, mock labels, or guideline rates. Deterministic **Eq. 3.1** (Diversion) and **Eq. 3.2** (DHI = `1.898` on parcels A, B, C) remain intact as baselines.

## Official Data Sources

| Column(s) | Dataset / Source | Licence |
|---|---|---|
| `diverted_label` (1 = crops -> built, 0 = stable crops) | Google Earth Engine `GOOGLE/DYNAMICWORLD/V1` (10 m) | CC BY 4.0 |
| `ndvi_2020`, `ndvi_2025`, `ndvi_degradation` | `COPERNICUS/S2_SR_HARMONIZED` (masked via `SCL` classes 4 & 5 to avoid the Jan 2022–Feb 2024 `QA60` outage) | Copernicus Open |
| `elevation_m`, `slope_deg` | `USGS/SRTMGL1_003` (30 m) | Public Domain |
| `rainfall_anomaly_mm` | `UCSB-CHC/CHIRPS/V3/DAILY_SAT` (CHIRPS v3; v2 ends Dec 2026), fallback `data/indore_climate_1991_2025.csv` | Public Domain / CC BY 4.0 |
| `dist_infra_km`, `canal_irrigation` | PostGIS `spatial_layers` (OpenStreetMap via `fetch_osm_layers.py`) | ODbL 1.0 |
| `circle_rate_var_pct` (optional) | MP IGR / Sampada (`mpigr.gov.in`) manual CSV using `data/indore_circle_rates_template.csv` | Manual extract only |

## Step-by-Step (Windows PowerShell 5.1)

1. **Export satellite features from Google Earth Engine (free for academic/research):**
   * Open `https://code.earthengine.google.com/`
   * Paste `backend/app/scripts/gee_indore_diversion_export.js` and click **Run**.
   * In the **Tasks** tab, run `indore_diversion_raw_export` to save `indore_diversion_raw.csv` to Google Drive.
   * Place the downloaded CSV at `data\indore_diversion_raw.csv`.

2. **Populate PostGIS road/canal layers (if not already populated):**
   ```powershell
   docker compose exec -T backend python -m app.scripts.fetch_osm_layers
   ```

3. **Copy inputs into the backend container (needed if `./data` is not bind-mounted), enrich with PostGIS proximity, and train:**
   ```powershell
   docker compose exec -T backend mkdir -p /srv/data /srv/models
   docker compose cp "data\indore_diversion_raw.csv" backend:/srv/data/indore_diversion_raw.csv
   docker compose cp "data\indore_climate_1991_2025.csv" backend:/srv/data/indore_climate_1991_2025.csv

   # Optional: if you filled real MP IGR guideline changes in data\indore_circle_rates.csv
   # docker compose cp "data\indore_circle_rates.csv" backend:/srv/data/indore_circle_rates.csv

   # Enrich with PostGIS ROAD / CANAL proximity
   docker compose exec -T backend python -m app.scripts.enrich_diversion_features --input-csv /srv/data/indore_diversion_raw.csv --output-csv /srv/data/indore_diversion_labeled.csv --climate-csv /srv/data/indore_climate_1991_2025.csv

   # Train HistGradientBoostingClassifier & write model card
   docker compose exec -T backend python -m app.scripts.train_diversion_ml --input-csv /srv/data/indore_diversion_labeled.csv

   # Copy trained artifacts back to your host repo
   docker compose cp backend:/srv/data/indore_diversion_labeled.csv "data\indore_diversion_labeled.csv"
   docker compose cp backend:/srv/models/diversion_ml_latest.joblib "backend\models\diversion_ml_latest.joblib"
   docker compose cp backend:/srv/models/diversion_ml_card.json "backend\models\diversion_ml_card.json"
   ```

4. **Verify via API:**
   * Open `http://localhost:8000/docs` and call `GET /api/v1/models/cards` to inspect `diversion_ml_card.json` alongside your 6 existing committed model cards.
   * Existing `GET /api/v1/models/registry` stays at 6 committed models so `test_registry_endpoint_lists_all_models` continues passing without weakening the test.
