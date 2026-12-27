# land-gov-platform (Indore District)

National Digital Platform for Research, Policy Innovation, and Evidence-Based Land Governance — **Indore District Scope** (B.Tech Minor Project Prototype).

> **Data Provenance Notice:** All seeded parcels (`DEMO BOUNDARY`), court cases, model coefficients, innovation demo programs, and demo user accounts are **mock data** for academic demonstration only. Every record and endpoint labels provenance as `REAL` or `DEMO`. Official portals (**MP Bhulekh / WebGIS** and **eCourts India**) are **link-out only** (no scraping, no CAPTCHA/login bypass, no invented APIs).

## Tech Stack

- **Frontend:** Next.js 16 (App Router, Turbopack), TypeScript, Tailwind CSS v4, MapLibre GL + Deck.gl, Recharts, Lucide icons, Light/Dark design tokens
- **Backend:** FastAPI, SQLAlchemy (async), GeoAlchemy2, Shapely, Pydantic v2, PyJWT, bcrypt, ReportLab, OpenAI SDK (optional LLM key with extractive fallback)
- **Database & Cache:** PostgreSQL (PostGIS + pgvector), Redis 7, Celery worker
- **Docs & Contract:** See [`docs/CONTRACT.md`](docs/CONTRACT.md) and live Swagger UI at `http://localhost:8000/docs`

## Quick Start

1. Copy the environment template and adjust values if needed:
   ```bash
   cp .env.example .env
   ```
   Optional `.env` keys:
   - `DATA_GOV_IN_API_KEY` — enables live `data.gov.in` sync in Data Hub
   - `OPENAI_API_KEY` — enables LLM synthesis in AI Research Assistant (otherwise deterministic no-key extractive mode is used)

2. Start the full stack (PostgreSQL + PostGIS/pgvector, Redis, FastAPI, Celery worker, Next.js frontend):
   ```bash
   docker compose --profile frontend up -d --build --wait
   ```
   On a fresh database, `db/init.sql` and `db/run_migrations.sh` automatically apply all sorted SQL migrations in `db/migrations/` (`001`–`006`).

3. Seed contiguous shared-boundary Indore `DEMO BOUNDARY` parcels (preserves parcels `A`, `B`, `C` so DHI stays `1.898`):
   ```bash
   docker compose exec -T backend python -m app.scripts.seed_indore_cadastral
   ```

4. Verify the baseline Dispute Hazard Index (DHI) check for parcels `A` (`0.989`), `B` (`0.520`), `C` (`0.389`) = **`1.898`**:
   ```bash
   docker compose exec -T db psql -U landgov -d landgov < db/dhi_check.sql
   ```

## Application Screens

| Route | Feature |
|---|---|
| `/` | Platform overview |
| `/login` | Sign in & self-registration (pending admin approval queue) |
| `/map` | Indore GIS Workspace — ParcelMap, Draw/Measure tools, Simulation, Corridor Planner, Heatmaps, Temporal Swipe, GeoJSON Import/Export, Parcel Dossier |
| `/dashboard` | Linked Governance Dashboard cross-filtered with embedded map |
| `/analytics` | Multi-year NDVI trends, spatial hotspots, Indore village comparison, explainable DHI/Diversion score breakdowns |
| `/simulations` | Policy Simulation Sandbox with formulas, assumptions, `±15%` uncertainty band & Evidence Trail |
| `/data-hub` | 12 Indore connectors (`OpenStreetMap`, `Bhuvan WMS`, `data.gov.in`, `Sentinel-2`, `ESA WorldCover`, `Open-Meteo`, `SRTM`, `Census 2011`, `OpenAlex`, `India Code PDFs`, link-out `MP Bhulekh` / `eCourts`), Village Data Quality Scores |
| `/repository` | Unified repository of papers, policies, datasets & legal docs with SHA-256 hashes |
| `/search` | Hybrid pgvector + BM25 search with Reciprocal Rank Fusion |
| `/assistant` | AI Research Assistant (grounded synthesis, `"not enough evidence"` guard, extractive/LLM badge), NDVI trend forecast, Hindi/English parcel summaries |
| `/workspaces`, `/workspaces/[id]` | Collaborative workspaces with roles, resources, map-pinned comments & activity |
| `/innovation` | Hackathons, grants, pilot projects, submissions, rubric scoring & Indore pilot map |
| `/admin` | Pending registration approval queue, RBAC user management & immutable audit log viewer |
| `/admin/api-keys` | Scoped API key management (SHA-256 hashed, one-time reveal, Redis rate limits), OGC API – Features URLs & GeoJSON export reference |

## Database Migrations (`db/migrations/`)

- `001_phase1_expansion.sql` — NDVI history, spatial layers, saved scenarios, workspace comments, notifications
- `002_phase1_parcels.sql` — `khasra_number`, `data_source`, `verification_status`, `is_demo` + village/khasra index
- `003_phase2_data_hub.sql` — `data_hub_sources`, `indore_climate_observations`, `indore_research_papers` (12 Indore connectors)
- `004_phase3_repository_assistant.sql` — Repository tags, versioning, bilingual summaries (`summary_en`, `summary_hi`)
- `005_phase6_innovation.sql` — Innovation programs, applications, reviews & PostGIS pilot sites (3 Indore demo programs)
- `006_phase7_api_keys_ogc.sql` — `api_keys` table + `users.approval_status` / `users.requested_role`

To apply migrations manually on an existing database volume (all scripts are idempotent):
```powershell
foreach ($m in '001_phase1_expansion.sql','002_phase1_parcels.sql','003_phase2_data_hub.sql','004_phase3_repository_assistant.sql','005_phase6_innovation.sql','006_phase7_api_keys_ogc.sql') {
  Get-Content "db/migrations/$m" -Raw | docker compose exec -T db psql -U landgov -d landgov
}
```

## Importing Real Digitized Indore Cadastral Boundaries

The platform accepts **GeoJSON** (`.geojson`/`.json`) or **zipped Shapefiles** (`.zip`) digitized from official village maps:

1. Use the **Cadastral Importer** modal or call:
   - `POST /api/v1/parcels/import/preview` (multipart `file`, `source_srid`, `village`) — reprojects to `EPSG:4326`, validates OGC geometry (`ST_IsValid`), checks overlaps against existing parcels, and returns a preview without saving.
   - `POST /api/v1/parcels/import/commit` — saves validated non-overlapping parcels.
2. Requires an authorized role (`RESEARCHER`, `POLICYMAKER`, `GOVT_OFFICIAL`, or `INSTITUTE`). `PUBLIC` accounts receive `403`.
3. Provide your own digitized official files — never fabricate official cadastral boundaries.

## Scoped API Keys, GeoJSON Export & OGC API – Features

- Manage keys at `/admin/api-keys` (`POST/GET/DELETE /api/v1/api-keys`). Secrets are SHA-256 hashed, shown once at creation, audited on create/revoke, and rate-limited per minute via Redis (`429` with `Retry-After` and `X-RateLimit-*` headers).
- Supported scopes: `read:parcels`, `export:geojson`, `read:ogc`.
- Endpoints (accept Bearer JWT or `X-API-Key` header; RBAC masking preserved):
  - `GET /api/v1/ogc/collections`
  - `GET /api/v1/ogc/collections/indore_parcels/items?village=&bbox=&limit=`
  - `GET /api/v1/exports/parcels.geojson?village=&bbox=&limit=`

```bash
curl -H "X-API-Key: YOUR_API_KEY" "http://localhost:8000/api/v1/ogc/collections/indore_parcels/items?limit=25"
```

## Demo Accounts (Mock)

All demo accounts use password `Demo@12345` (change or disable before any public deployment):

- `public@demo.in` (`PUBLIC` — court cases masked as `"hidden for your role"`)
- `industry@demo.in` (`INDUSTRY_EXPERT` — court cases masked as `"hidden for your role"`)
- `researcher@demo.in` (`RESEARCHER`)
- `policy@demo.in` (`POLICYMAKER`)
- `official@demo.in` (`GOVT_OFFICIAL`)
- `institute@demo.in` (`INSTITUTE`)
- `admin@demo.in` (`GOVT_OFFICIAL`, `is_admin=true`)

## Running Tests & Production Build

```bash
# Backend unit, integration (Phases 0-7) & RAG tests
docker compose exec -T backend pytest -p no:cacheprovider /srv/tests/unit /srv/tests/integration /srv/tests/rag -q

# Frontend production build & TypeScript check
cd frontend && npm run build
```

## Audited Leak-Free Models & Limits (`ml/`, `backend/app/ml_models/`, `backend/models/`)

All decision-support models use public **PARIVESH** records (MoEFCC via `planemad/india-environmental-approvals`, **ODbL 1.0**, `157,067` proposals across 36 states/UTs, snapshot `2026-10-21`), **Open-Meteo ERA5** (`1991–2025`, `12,784` daily Indore rows, **CC-BY-4.0**), and **NOAA PSL ONI/Niño 3.4** indices.

### Leakage Audit & Remediation
- **Excluded as leaking the outcome:** `Category`, `Project Category`, `Project Category (Code)`, `Organization Legal Status`, and `form_type` (their fill rates depend on post-filing stage/outcome).
- **Removed leaky artifacts:** `survival_hgb_latest.joblib` and `survival_followup.joblib` were deleted. Older `survival_latest.joblib` and `outcome_screening.joblib` were retrained strictly without the 5 leaking fields.
- **Served on `/models/audited` (Proposal Check):**
  - **Approval within 180 days:** ML AUC `0.757` vs **historical state+sector rate `0.764`** → serves **historical rate**
  - **Approval within 365 days:** ML AUC `0.748` vs **historical state+sector rate `0.782`** → serves **historical rate**
  - **Rejection or return risk:** ML AUC **`0.790`** vs baseline `0.754` (MP only `0.682`, rare-class AP `0.223` vs `6.8%` prevalence) → serves **model as advisory review flag**
  - **Sector auto-tagger (from description):** accuracy **`0.94`** (majority guess `0.57`), macro-F1 `0.46` → serves **text classifier as suggestion**
- **Retrained leak-free diagnostic models (`backend/models/`):**
  - **CoxPH Survival (leak-free):** C-index **`0.6369`** vs State-KM `0.6027` / Global KM `0.5000` (`180d err: 10.64%`, `365d err: 2.30%`)
  - **Rejection Screening (leak-free tabular):** Log-loss **`0.2123`** vs constant `0.2499`; PR-AUC `0.2479` (`3.63×` lift)
  - **Unit-Error Anomaly Detector:** Rules (`cost > 1e7` lakhs, `land > 5e5` ha) + `IsolationForest` (`157,067` rows)
  - **Indore Climate + ENSO Anomaly Model:** Unseen `2019–2025` test years beat `1991–2018` monthly climatology on water balance (MAE **`48.11 mm`** vs `49.46 mm`, R² `0.7838`) and rainfall (MAE **`37.79 mm`** vs `38.66 mm`, RMSE `73.79 mm`).
- **Known limits:**
  - Approval rates rose over time (2022–2026), so past rates and models tend to under-predict recent filings.
  - Environmental approval does **not** mean construction has started or finished.
  - **DHI (Eq. 3.2)** and **Agricultural Diversion (Eq. 3.1)** stay rule-based formulas: there are no labelled Indore court-case or diversion outcome datasets.

## Real Village Boundary Loaded

- **Rau (`osm_id=16636170`, 116 vertices, `ODbL 1.0`)** imported into `spatial_layers` (`VILLAGE_BOUNDARY`, `is_mock = FALSE`) via `python -m app.scripts.import_real_village` from [rau_osm_boundary.geojson](db/seed/rau_osm_boundary.geojson).
- This is a real administrative boundary from OpenStreetMap — **not** an official MP Bhulekh khasra parcel map. The 18 `Rau (mock)` parcels (`A`–`R`) remain explicitly tagged `DEMO` so `db/dhi_check.sql` stays **`1.898`**.

## Deploying on Render (Backend) & Vercel (Frontend)

1. **Database (PostGIS + pgvector):** Provision a PostgreSQL 16 database with `postgis` and `vector` extensions (e.g., Neon, Supabase, or Render Postgres with extensions) and run `db/init.sql` + migrations `001`–`011`.
2. **Backend API on Render:** Create a Blueprint from [`render.yaml`](render.yaml) (Docker build from `backend/Dockerfile` + free Redis). Set `DATABASE_URL`, `SYNC_DATABASE_URL`, and `CORS_ORIGINS` (your Vercel URL). `JWT_SECRET` auto-generates.
3. **Frontend on Vercel:** Import the repository with Root Directory = **`frontend`** (uses [`frontend/vercel.json`](frontend/vercel.json)). Set `NEXT_PUBLIC_API_URL` to your Render API URL.
4. **Before public launch:** Disable or rotate all `Demo@12345` demo accounts, keep `"academic prototype, not an official record"` notices visible, and verify `GET /health` + `GET /api/v1/models/audited/card`.

## Resetting the Database

`db/init.sql` runs only when the `pgdata` volume is empty. To start fresh locally (erases local DB data):

```bash
docker compose down -v
docker compose --profile frontend up -d --build --wait
```
