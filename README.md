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

## Resetting the Database

`db/init.sql` runs only when the `pgdata` volume is empty. To start fresh locally (erases local DB data):

```bash
docker compose down -v
docker compose --profile frontend up -d --build --wait
```
