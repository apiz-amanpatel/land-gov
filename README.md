# land-gov-platform

National Digital Platform for Research, Policy Innovation, and Evidence-Based Land Governance (Prototype).

> **Mock Data Notice:** All parcels, court cases, model coefficients, and demo user accounts seeded in this prototype are **mock data** for academic demonstration only.

## Architecture & Contract

See [`docs/CONTRACT.md`](docs/CONTRACT.md) for the full system architecture, integration map, RBAC matrix, and REST API specification.

## Quick Start (Phase 1 — Database & Redis)

1. Copy the environment template:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL (PostGIS + pgvector) and Redis:
   ```bash
   docker compose up -d --build db redis
   docker compose ps
   ```
3. Verify the 13 application tables and the Dispute Hazard Index (DHI) seed total (`1.898`):
   ```bash
   docker compose exec -T db psql -U landgov -d landgov < db/dhi_check.sql
   ```

## Running Full Stack (Later Phases)

- **Phases 1–3:** `docker compose up -d --build`
- **From Phase 4 (with Celery worker):** `docker compose --profile worker up -d --build`
- **From Phase 6 (with Next.js frontend + worker):** `docker compose --profile frontend up -d --build`

## Resetting the Database

`db/init.sql` runs only when the `pgdata` volume is empty. To reapply schema changes locally (this erases local database data):

```bash
docker compose down -v
docker compose up -d --build db redis
```

## Demo Accounts (Mock)

All demo accounts use password `Demo@12345` (change or disable before any public deployment):

- `public@demo.in` (`PUBLIC`)
- `researcher@demo.in` (`RESEARCHER`)
- `policy@demo.in` (`POLICYMAKER`)
- `official@demo.in` (`GOVT_OFFICIAL`)
- `institute@demo.in` (`INSTITUTE`)
- `industry@demo.in` (`INDUSTRY_EXPERT`)
- `admin@demo.in` (`GOVT_OFFICIAL`, `is_admin=true`)
