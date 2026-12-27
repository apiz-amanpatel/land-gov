# Viva Defense Q&A & Backup Demo Script

**Project:** National Digital Platform for Land Governance — Indore District Scope (Academic Prototype)
**Team:** Akash Choudhary • Akash Thosre • Aman Patel
**Stack:** Next.js 16 (Turbopack) + MapLibre GL + Recharts • FastAPI • PostgreSQL 16 (PostGIS + pgvector) • Redis • Celery
**Verification baseline:** `106/106` backend pytest tests passing • `db/dhi_check.sql` = `1.898` (Parcels A/B/C) • `33/33` Next.js production routes built

---

## Part 1: 4–5 Minute Backup Demo Recording Script

Use **OBS Studio** or **Windows Game Bar (`Win + Alt + R`)** at `1440×900` or `1920×1080`.
Before recording, confirm Docker Compose is running (`http://localhost:3000` and `http://localhost:8000/health`).

### Scene 1 — Citizen Public Portal & Real Khasras (`0:00 – 1:10`, Presenter: Akash Choudhary)
1. Open **`http://localhost:3000/`**.
   - Point out the top banner: *Academic Prototype — Not an official government record*.
   - Point out the live database KPI strip (Parcels, OSM features, Synced sources).
2. Click **Real Field Map** (`/public/fields`).
   - Point out the persistent amber **`NOT A CERTIFIED COPY`** notice with official link-out buttons (**MP Bhulekh**, **IGRMP**, **eCourts India**, **MP RCCMS**).
   - Pick **`Rau › Ahir Khedi`** in the village dropdown, enter khasra **`146/2`**, click **Find**.
   - Click **Open Full Report** → navigates to `/public/map?village=Ahir%20Khedi&khasra=146%2F2&ulpin=80L8LPD8P4HCH0`.
   - Highlight: emerald **`REAL`** badge, 2023 building share, role-masked court cases (`hidden for your role`), EN/HI plain-language summary, and **PDF Report** download button.
3. Open **`http://localhost:3000/public/calculator`**.
   - Enter **`Rau`**, **`AGRICULTURAL`**, **`1000` sq.m**, click **Calculate**.
   - Point out the emerald **`REAL OFFICIAL RATE`** card (`₹8,000/sq.m`, Guideline Value `₹80,00,000`, Total `₹88,40,000`) sourced from the published FY 2026–27 IGRMP PDF.
   - Switch land use to **`PERI_URBAN`** and click **Calculate** → point out that missing official rows transparently fall back to **`DEMO RATE (INDICATIVE)`** (`₹8,500/sq.m`), while unknown villages return *"Rates are never invented."*

### Scene 2 — GIS Workspace, Corridor Planner & Policy Sandbox (`1:10 – 2:30`, Presenter: Akash Thosre)
1. Open **`http://localhost:3000/login`** and sign in with **`policy@demo.in` / `Demo@12345`**.
2. Open **`http://localhost:3000/map`**.
   - Search **`Ahir Khedi`** + **`146/2`** in the parcel search bar and click the `REAL` result.
   - Show the map auto-zooming to the real polygon and opening the **Parcel Dossier & Evidence** drawer with `NOT A CERTIFIED COPY`, building share, nearby OSM infrastructure, bilingual summary, and **Download Khasra Report (PDF)**.
   - Switch the left sidebar tab to **Corridor** and click **Compare Routes**.
   - Point out the emerald **`REAL`** badge: Route A (`343` khasras, `1` high-pressure), Route B (`315` khasras, `9` high-pressure), Route C (`421` khasras, `13` high-pressure) computed over all `62,527` real khasras in `< 0.1 s` using indexed PostGIS `ST_Buffer` + `ST_Intersects`.
3. Open **`http://localhost:3000/simulations`**.
   - Enter village **`Bijalpur`** (or **`Rau`**), choose **`RESIDENTIAL`** zoning, adjust buffer width and circle-rate multiplier, click **Run Policy Simulation**.
   - Point out the exact formulas, RFCTLARR Act 2013 assumptions, `±15%` uncertainty band, and Evidence Trail.

### Scene 3 — ML Suite, Proposal Check & Hybrid RAG (`2:30 – 3:45`, Presenter: Akash Thosre / Aman Patel)
1. Open **`http://localhost:3000/models`**.
   - Show the **Audited & Leak-Free** holdout table (purged temporal split across `157,067` All-India PARIVESH records, ODbL 1.0) and explicitly point out the leaking columns that were excluded (`Category`, `Project Category`, `Organization Legal Status`).
   - Run a sample prediction in the **Proposal Timeline Predictor** / **Proposal Check** (`/models/audited`) with sector **`school`** or `Building Construction` and state `Madhya Pradesh`.
   - Highlight SHAP / feature contributions and honest serving decisions (where the historical state+sector baseline beat ML on 180/365-day approval timing, we serve the historical rate instead of forcing ML).
2. Open **`http://localhost:3000/data-hub`**.
   - Show the transparent connector statuses (`SYNCED`, `LINK_OUT_ONLY`, `API_KEY_REQUIRED`, `NOT_IMPLEMENTED` — never faking live connections).
3. Open **`http://localhost:3000/projects`**.
   - Show the **234 real Indore PARIVESH proposals** with the disclaimer that environmental approval (`APPROVED`) does **not** mean construction is ongoing or finished (`NOT_REPORTED`).

### Scene 4 — RBAC, Zero-PII & Verification Wrap-Up (`3:45 – 4:30`, Presenter: Aman Patel)
1. Sign out and sign in as **`public@demo.in` / `Demo@12345`**.
   - Show that **Analytics & Tools** and **Administration** are completely hidden from the sidebar, and court case details display **`hidden for your role`**.
2. Sign out and sign in as **`admin@demo.in` / `Demo@12345`**.
   - Point out the **`ADMIN`** badge in the header, open **`/admin`** (user approval queue & immutable audit log) and **`/admin/api-keys`** (SHA-256 hashed scoped API keys & OGC API – Features endpoints).
3. Close with one terminal slide/check showing `db/dhi_check.sql` = **`1.898`** (Parcels A/B/C) and `106/106` pytest tests passing.

### Demo Login Credentials (Mock Accounts — Password: `Demo@12345`)
| Email | Role | Key Visibility |
|---|---|---|
| `public@demo.in` | `PUBLIC` | Citizen portal only; court cases masked (`hidden for your role`) |
| `industry@demo.in` | `INDUSTRY_EXPERT` | Court cases masked (`hidden for your role`) |
| `researcher@demo.in` | `RESEARCHER` | Analytics, ML models, simulations, dispute summaries |
| `policy@demo.in` | `POLICYMAKER` | Full GIS dossier, corridor planner, policy sandbox |
| `official@demo.in` | `GOVT_OFFICIAL` | Full dispute records, rate uploads, maker-checker approval |
| `admin@demo.in` | `GOVT_OFFICIAL` (`is_admin=true`) | User approval queue, immutable audit logs, API keys |

---

## Part 2: 15 Likely Viva Questions & Answers

**1. Why did you choose PostGIS over storing GeoJSON files directly?**
PostGIS provides true spatial indexing (`GiST`), CRS reprojection (`EPSG:4326` ↔ geodesic meters), geometry validation (`ST_IsValid`, `ST_MakeValid`), and fast server-side intersection/buffer queries. For example, our corridor planner intersects buffers across **62,527 real Indore khasra polygons** in ~`0.05 s` using `ST_Buffer(g::geography, radius)::geometry` paired with `ST_Intersects`, which would be impractical in plain JavaScript or flat JSON files.

**2. Why did the corridor query drop from 1.61 s to 0.05 s?**
`ST_DWithin(geometry::geography, ...)` casts every stored polygon to `geography` at query time, bypassing the `GiST` index on the `geometry` column. Pre-buffering the route line once in `geography` and casting back to `geometry` lets PostgreSQL use `idx_fields_geom` with `ST_Intersects`, achieving a **~32× speedup** (`1.61 s → 0.05 s`).

**3. What is ULPIN (Bhu-Aadhaar) and how do you handle missing ULPINs?**
ULPIN is a 14-character unique land parcel identifier anchored to geo-referenced polygon coordinates under DILRMP. In our real Indore dataset (`indore_parcels.csv.gz`), 62,500 fields carry ULPINs and **27 fields have empty ULPINs**. Both our API (`/parcels/search`) and UI (`Download PDF` button) explicitly guard against blank ULPINs rather than fabricating IDs or crashing.

**4. Explain Equation 3.1 (Agricultural Diversion) and Equation 3.2 (DHI).**
- **Eq. 3.1 (Diversion Probability):** Rule-based sensitivity model combining multi-year NDVI vegetation change, distance to infrastructure corridors, circle-rate variance, and canal irrigation access.
- **Eq. 3.2 (Dispute Hazard Index, DHI):** Weighted composite of pending litigation density (pending cases ÷ parcel area), unverified boundary indicator, and ownership fragmentation (`ln(1 + owner_count)`). It is deterministically verified via `db/dhi_check.sql` against baseline parcels **A (`0.989`) + B (`0.520`) + C (`0.389`) = `1.898`**. Both scores are explicitly labeled *rule-based / advisory*, not trained ML.

**5. Why did you use MapLibre GL instead of Mapbox?**
MapLibre GL JS is open-source (BSD-3-Clause), requires **no proprietary API token or billing account** to render maps, works seamlessly with OpenStreetMap, CARTO, and Esri raster tiles, and prevents vendor lock-in or quota failures during academic deployment and viva demos.

**6. How did you avoid target leakage in your ML models?**
When auditing the `157,067` All-India PARIVESH records, we identified fields that encode or leak the eventual outcome (`Category`, `Project Category`, `Project Category Code`, `Organization Legal Status`) and excluded them. We also evaluated with a **purged temporal split** (training on earlier applications, testing on later unseen applications) so future approvals never leak into training.

**7. What do your CoxPH survival model and SHAP explanations show?**
The leak-free CoxPH survival model estimates approval-time hazard curves and highlights which non-leaking project attributes (e.g., sector, state, land area, cost, forest land) push predicted timelines longer or shorter. Where a simple **historical state+sector rate** outperformed ML on held-out 180/365-day approval AUC (`0.764` vs `0.757` and `0.782` vs `0.748`), we honestly serve the historical rate instead of claiming ML won.

**8. How does your real farmland building-pressure model differ from legal land diversion?**
The shipped building-pressure model (`ml/train_conversion.py`) was trained on **376,050** Indore fields mapped as farmland in Bhuvan SISDP (2016–19) that had ≥10% building coverage in Google Open Buildings (2023) (`2.72%` positive rate, village-holdout AUC `0.85`). It measures **observed physical building**, **not** legal diversion orders under MPLRC Section 172, and every map/report states this limitation explicitly.

**9. How does your Hybrid RAG Search work?**
`hybrid_search` combines **pgvector** cosine similarity (semantic search) and **BM25Okapi** lexical ranking over `document_chunks`, fusing the top rankings with **Reciprocal Rank Fusion (RRF, `k = 60`)**. When a query lacks lexical hits and falls below cosine threshold `0.20`, it returns an empty result and `null` answer instead of hallucinating. When an LLM key is configured, it runs with `timeout=10.0, max_retries=0` and instructs the model to treat passages as untrusted data and cite `chunk_id` values.

**10. How do you enforce RBAC dispute masking?**
Dispute visibility is enforced **server-side in FastAPI** (not merely hidden in CSS). For `PUBLIC` and `INDUSTRY_EXPERT` roles, `/parcels`, `/parcels/search`, `/parcels/{ulpin}/dossier`, `/public/know-your-land`, `/summaries/parcel/{ulpin}`, `/spatial/corridor`, and `/reports/pdf` either omit litigation fields or return `"hidden for your role"`.

**11. How do you ensure DPDP Act zero-PII compliance?**
- `cadastral_fields` contains **zero owner names, addresses, or personal identifiers**.
- `import_guideline_rates.py` and `import_court_cases.py` enforce strict header guards (`PiiColumnError`) that abort before inserting any row if columns like `owner_name`, `petitioner`, `respondent`, `party_name`, `mobile`, `email`, or `aadhaar` appear.
- Public grievance contacts are **SHA-256 hashed** (`contact_hash`) and never returned publicly.

**12. Why are MP Bhulekh, IGRMP, eCourts, and MP RCCMS link-out only?**
Government portals enforce terms of use, CAPTCHAs, or authenticated citizen flows. Scraping or bypassing access controls is illegal and unethical. Our platform strictly uses **officially published open datasets** (e.g., IGRMP's public FY 2026–27 guideline PDF with zero login/CAPTCHA), **anonymized CSV importers**, and **persistent `NOT A CERTIFIED COPY` link-outs** to the official portals.

**13. How do you prevent misleading `DEMO` vs `REAL` data on screen?**
Every database table (`guideline_rates`, `land_parcels`, `datasets`, `indore_climate_observations`, `documents`) tracks `is_demo`. The UI renders emerald **`REAL`** badges for verified open/official records and amber **`DEMO`** badges for synthetic/indicative fallback rows (e.g., `Rau + AGRICULTURAL` shows `REAL OFFICIAL RATE ₹8,000/sq.m`, while `Rau + PERI_URBAN` shows `DEMO RATE (INDICATIVE)`).

**14. How is your API secured for external GIS tools (like QGIS)?**
`/admin/api-keys` creates **scoped API keys** (`read:parcels`, `export:geojson`, `read:ogc`) stored strictly as **SHA-256 hashes**, displayed only once at creation, audited on create/revoke, rate-limited per minute via Redis (`429` + `Retry-After`), and preserving identical RBAC dispute masking on OGC API – Features endpoints.

**15. What are the main limitations and what would come next in production?**
1. No official RTI-sourced Indore diversion orders or revenue court case outcomes yet (`field_court_cases` has `0` rows).
2. Satellite diversion change-detection (`gee_indore_diversion_export.js`) requires a Google Earth Engine export before training.
3. Official guideline rates are loaded for 9 key Indore/Rau villages; extending to all 449 pages and deploying managed Postgres/Render + Vercel would complete production rollout.
