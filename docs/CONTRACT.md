# Architecture, Integration Map & REST API Contract

## 1. Architecture and Integration Map

```text
Browser :3000 Next.js (Mapbox GL + Deck.gl)
  | HTTPS/JSON, Authorization: Bearer <JWT>, CORS
  v
FastAPI backend :8000 /api/v1
  |-- auth, RBAC         -> users, audit_logs
  |-- parcels            -> land_parcels, court_cases
  |-- search (vec+BM25)  -> documents, document_chunks
  |-- datasets, documents -> datasets + file volume or S3
  |-- workspaces         -> workspaces, workspace_members, workspace_resources
  |-- simulations        -> insert QUEUED row in simulation_runs, run_parcels
        | run_id
        v
Redis :6379 --> Celery worker --> reads land_parcels, court_cases
                                  Eq 3.1 / Eq 3.2 --> writes simulation_runs.result
  ^
Browser polls GET /simulations/{run_id}

PostgreSQL 16 + PostGIS + pgvector  db:5432
```

### Service Wiring

| From -> To | Address | Setting |
| --- | --- | --- |
| Browser -> API | `http://localhost:8000` (never `backend:8000`) | `NEXT_PUBLIC_API_URL` |
| API -> database | `db:5432` | `DATABASE_URL` (asyncpg) |
| Worker -> database | `db:5432` | `SYNC_DATABASE_URL` (psycopg) |
| API, worker -> queue | `redis:6379` | `REDIS_URL` |
| API allows browser origin | `http://localhost:3000` | `CORS_ORIGINS` |

### JWT Flow

`POST /api/v1/auth/login` checks the bcrypt hash and returns an HS256 token (`sub`, `role`, `iat`, `exp`, 60 minutes). The frontend keeps it in `sessionStorage` and sends it as a `Bearer` header. The API reloads the user on every request, so a disabled account or changed role takes effect at once. A `401` sends the user to login; a `403` shows "not permitted". `sessionStorage` is readable by injected scripts, so a production version should move to `HttpOnly` cookies with CSRF protection.

### RBAC Matrix

| Action | PUBLIC | RESEARCHER | POLICYMAKER | GOVT_OFFICIAL | INSTITUTE | INDUSTRY_EXPERT |
| --- | --- | --- | --- | --- | --- | --- |
| Search | public docs | all | all | all | all | all |
| View parcels | yes | yes | yes | yes | yes | yes |
| Dispute data | hidden | flag + count | full | full | flag + count | hidden |
| Run simulations | 403 | yes | yes | yes | yes | 403 |
| Upload datasets/documents | 403 | yes | 403 | yes | yes | 403 |
| Create workspace | 403 | yes | yes | yes | yes | 403 |
| Create parcel | 403 | 403 | 403 | yes | 403 | 403 |

- **Roles (6):** `PUBLIC`, `RESEARCHER`, `POLICYMAKER`, `GOVT_OFFICIAL`, `INSTITUTE`, `INDUSTRY_EXPERT`.
- **Admin:** Separate `is_admin` flag. Admins manage users and integrations, and **cannot** run simulations.

### DHI Rounding Rule

Round each parcel's DHI score to 3 decimal places before summing (`0.989 + 0.520 + 0.389 = 1.898`, mean `0.633`).

---

## 9. REST API Specification

Base path: `/api/v1`. All routes except login and register require a `Bearer` token.

| Method and path | Roles | Success | Main errors |
| --- | --- | --- | --- |
| `POST /auth/login`, `/auth/register` | anyone | 200, 201 | 401, 409, 429 |
| `GET /auth/me` | any | 200 | 401 |
| `GET /parcels?bbox=` | any (masked) | 200 | 422 |
| `GET /parcels/{ulpin}` | any (masked) | 200 | 404 |
| `POST /parcels` | `GOVT_OFFICIAL` | 201 | 403, 409, 422 |
| `POST /simulations/diversion`, `/simulations/dhi` | simulation roles | 202 | 403, 422, 503 |
| `GET /simulations/{run_id}` | run owner | 200 | 404 |
| `GET /search?q=` | any (filtered) | 200 | 422 |
| `GET, POST /documents`, `/datasets` | read any, write upload roles | 200, 201 | 403, 409, 413 |
| `/workspaces...` | workspace roles | 200, 201 | 403, 404 |
| `GET /dashboard/summary` | any | 200 | 401 |
| `/admin/users`, `/admin/integrations` | admin (`is_admin=true`) | 200 | 403 |

Public users read only documents marked `is_public = true`, including on list routes.

### Example Payloads

#### `GET /api/v1/parcels` (policymaker view; coordinates are lon, lat)

```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "geometry": {
        "type": "Polygon",
        "coordinates": [
          [
            [75.8, 22.64],
            [75.8, 22.641106],
            [75.801192, 22.641106],
            [75.801192, 22.64],
            [75.8, 22.64]
          ]
        ]
      },
      "properties": {
        "ulpin": "23000000000001",
        "label": "A",
        "village": "Rau (mock)",
        "land_use": "AGRICULTURAL",
        "area_hectares": 1.5,
        "owner_count": 4,
        "cadastral_verified": true,
        "dispute_flag": true,
        "pending_cases": 2,
        "cases": [
          {"case_number": "MOCK/2024/001", "status": "PENDING"},
          {"case_number": "MOCK/2025/014", "status": "PENDING"}
        ]
      }
    }
  ]
}
```

#### `POST /api/v1/simulations/diversion`

Request:
```json
{
  "parcel_ulpins": ["23000000000001"],
  "coefficients": {"b0": -2, "b1": 3, "b2": 2, "b3": 0.02, "b4": 1.5},
  "workspace_id": null
}
```

`202 Accepted`:
```json
{"run_id": "<uuid>", "status": "QUEUED"}
```

Completed `GET /api/v1/simulations/<uuid>`:
```json
{
  "run_id": "<uuid>",
  "model": "DIVERSION",
  "status": "SUCCEEDED",
  "result": {
    "parcels": [
      {
        "ulpin": "23000000000001",
        "probability": 0.3775,
        "terms": {
          "intercept": -2,
          "ndvi": 0.6,
          "proximity": 1.0,
          "circle_rate": 0.5,
          "irrigation": -0.6
        }
      }
    ],
    "disclaimer": "Advisory estimate for decision support. Not an executive or judicial determination."
  }
}
```

#### `POST /api/v1/simulations/dhi`

Request:
```json
{
  "parcel_ulpins": ["23000000000001", "23000000000002", "23000000000003"],
  "weights": {"w1": 0.5, "w2": 0.3, "w3": 0.2}
}
```

Completed result:
```json
{
  "total": 1.898,
  "mean_per_parcel": 0.633,
  "parcels": [
    {
      "ulpin": "23000000000001",
      "score": 0.989,
      "factors": {"litigation": 0.667, "unverified": 0, "fragmentation": 0.322}
    },
    {
      "ulpin": "23000000000002",
      "score": 0.520,
      "factors": {"litigation": 0, "unverified": 0.3, "fragmentation": 0.220}
    },
    {
      "ulpin": "23000000000003",
      "score": 0.389,
      "factors": {"litigation": 0.25, "unverified": 0, "fragmentation": 0.139}
    }
  ],
  "disclaimer": "Advisory estimate for decision support. Not an executive or judicial determination."
}
```

#### `GET /api/v1/search?q=social+impact+assessment&top_k=5`

```json
{
  "query": "social impact assessment",
  "answer": null,
  "results": [
    {
      "doc_id": "<uuid>",
      "chunk_id": "<uuid>",
      "title": "RFCTLARR Act, 2013",
      "section_ref": "Section 4",
      "content": "<passage from the ingested PDF>",
      "vector_rank": 2,
      "bm25_rank": 1,
      "score": 0.0325
    }
  ]
}
```
