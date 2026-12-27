"""Idempotent demo data seeder for local development and team review.

Adds 15 additional mock parcels around Rau, Indore (keeping the original 3
parcels A, B, C untouched so DHI=1.898 remains intact), mock court cases,
5 indexed educational/policy summary documents (explicitly labeled as summaries,
not official statutory text), 3 mock datasets, 3 collaborative workspaces,
and 2 completed simulation runs.

Usage:
    docker compose exec backend python -m app.scripts.seed_demo
"""

import json
from datetime import date, datetime, timezone

from sqlalchemy import text

from app.core.database import SyncSessionLocal
from app.models.document import Dataset, Document, DocumentChunk
from app.services.chunking import chunk_text
from app.services.dhi import compute_dhi
from app.services.diversion import compute_diversion
from app.services.embeddings import embed_texts
from app.services.storage import compute_sha256

EXTRA_PARCELS = [
    ("23000000000004", "D", "Rau (mock)", "103/1", "AGRICULTURAL", 1.8, 3, True, True, 0.28, 1.2, 32.0, 0.3, 75.8000, 22.6416, 0.0012, 0.0011),
    ("23000000000005", "E", "Rau (mock)", "103/2", "PERI_URBAN", 0.9, 5, False, True, 0.35, 0.8, 45.0, 0.1, 75.8015, 22.6416, 0.0010, 0.0010),
    ("23000000000006", "F", "Rau (mock)", "104/1", "RESIDENTIAL", 0.6, 2, True, False, 0.42, 0.5, 55.0, 0.0, 75.8030, 22.6416, 0.0011, 0.0010),
    ("23000000000007", "G", "Rau (mock)", "105/1", "COMMERCIAL", 0.5, 1, True, False, 0.48, 0.4, 60.0, 0.0, 75.8045, 22.6416, 0.0011, 0.0010),
    ("23000000000008", "H", "Rau (mock)", "106/1", "AGRICULTURAL", 2.4, 2, True, False, 0.08, 3.5, 12.0, 0.85, 75.8000, 22.6385, 0.0013, 0.0011),
    ("23000000000009", "I", "Rau (mock)", "106/2", "AGRICULTURAL", 1.6, 6, False, True, 0.19, 2.2, 22.0, 0.5, 75.8016, 22.6385, 0.0011, 0.0011),
    ("23000000000010", "J", "Rau (mock)", "107/1", "PERI_URBAN", 1.2, 4, False, True, 0.31, 1.1, 38.0, 0.2, 75.8030, 22.6385, 0.0012, 0.0011),
    ("23000000000011", "K", "Rau (mock)", "108/1", "AGRICULTURAL", 3.1, 1, True, False, 0.04, 5.2, 6.0, 0.92, 75.8045, 22.6385, 0.0013, 0.0012),
    ("23000000000012", "L", "Rau (mock)", "109/1", "FOREST_BUFFER", 2.8, 1, True, False, 0.02, 6.8, 4.0, 0.7, 75.7982, 22.6400, 0.0014, 0.0012),
    ("23000000000013", "M", "Rau (mock)", "110/1", "AGRICULTURAL", 1.4, 3, False, False, 0.15, 2.8, 18.0, 0.6, 75.7982, 22.6416, 0.0014, 0.0011),
    ("23000000000014", "N", "Rau (mock)", "111/1", "PERI_URBAN", 0.8, 5, True, True, 0.33, 0.9, 41.0, 0.15, 75.7982, 22.6385, 0.0014, 0.0011),
    ("23000000000015", "O", "Rau (mock)", "112/1", "RESIDENTIAL", 0.7, 2, True, False, 0.40, 0.6, 50.0, 0.0, 75.8045, 22.6400, 0.0012, 0.0011),
    ("23000000000016", "P", "Rau (mock)", "113/1", "AGRICULTURAL", 2.1, 4, False, True, 0.24, 1.7, 29.0, 0.35, 75.8000, 22.6431, 0.0012, 0.0011),
    ("23000000000017", "Q", "Rau (mock)", "114/1", "COMMERCIAL", 0.9, 3, True, True, 0.45, 0.3, 64.0, 0.0, 75.8016, 22.6431, 0.0011, 0.0011),
    ("23000000000018", "R", "Rau (mock)", "115/1", "AGRICULTURAL", 2.5, 2, True, False, 0.06, 4.4, 9.0, 0.88, 75.8031, 22.6431, 0.0013, 0.0011),
]

EXTRA_CASES = [
    ("23000000000004", "MOCK/2024/112", "District Revenue Court, Indore (Mock)", "PENDING", date(2024, 5, 14)),
    ("23000000000005", "MOCK/2024/145", "District Revenue Court, Indore (Mock)", "PENDING", date(2024, 7, 22)),
    ("23000000000005", "MOCK/2025/008", "Civil Judge Class-I, Indore (Mock)", "PENDING", date(2025, 1, 19)),
    ("23000000000009", "MOCK/2023/204", "Sub-Divisional Officer (Revenue), Rau (Mock)", "PENDING", date(2023, 11, 3)),
    ("23000000000010", "MOCK/2024/301", "District Revenue Court, Indore (Mock)", "PENDING", date(2024, 9, 10)),
    ("23000000000014", "MOCK/2025/044", "Civil Judge Class-I, Indore (Mock)", "PENDING", date(2025, 2, 11)),
    ("23000000000016", "MOCK/2024/289", "Sub-Divisional Officer (Revenue), Rau (Mock)", "PENDING", date(2024, 8, 27)),
    ("23000000000017", "MOCK/2025/061", "District Revenue Court, Indore (Mock)", "PENDING", date(2025, 3, 4)),
    ("23000000000006", "MOCK/2021/019", "District Revenue Court, Indore (Mock)", "DISPOSED", date(2021, 4, 12)),
    ("23000000000008", "MOCK/2022/088", "Sub-Divisional Officer (Revenue), Rau (Mock)", "DISPOSED", date(2022, 6, 30)),
]

DEMO_DOCUMENTS = [
    (
        "Summary of RFCTLARR Act 2013 — SIA, Consent & R&R (Not Official Statutory Text)",
        "POLICY_BRIEF",
        True,
        """Summary Note: This document is a plain-language educational summary of key themes in the RFCTLARR Act, 2013, for prototype demonstration only. It is not official statutory text; ingest the official Gazette PDF for authoritative legal citations.

Section 4 (Summary) — Social Impact Assessment (SIA).
Before acquiring land for a public purpose, the appropriate government is expected to consult local self-government bodies (Panchayat or Municipality) and conduct a Social Impact Assessment study examining public purpose, affected households, and impacts on livelihoods and common property resources.

Section 2 (Summary) — Prior Consent Provisions.
The Act introduces consent requirements for affected families in Public-Private Partnership (PPP) projects and private company acquisitions for public purpose before land acquisition proceeds.

Section 31 (Summary) — Rehabilitation and Resettlement Award.
The Collector issues a Rehabilitation and Resettlement (R&R) Award detailing entitlements for affected families in accordance with the Act's schedules.

Section 101 (Summary) — Return of Unutilised Land.
The Act includes provisions addressing the return of acquired land if it remains unutilised for the statutory period after taking possession.""",
    ),
    (
        "DILRMP & Bhu-Aadhaar (ULPIN) Cadastral Standards (Summary)",
        "POLICY_BRIEF",
        True,
        """Summary Note: Educational overview of cadastral data standards used in this prototype.

Section 1 — Unique Land Parcel Identification Number (ULPIN).
ULPIN (Bhu-Aadhaar) is a 14-character unique identifier assigned to land parcels based on geo-referenced polygon coordinates to link spatial cadastral maps with textual Record of Rights (RoR) entries.

Section 2 — Topology & CRS Validation.
In this platform, parcel geometries are stored in WGS 84 (EPSG:4326) and validated with PostGIS to prevent self-intersecting polygons or overlapping boundaries.""",
    ),
    (
        "Agricultural Diversion Model (Eq. 3.1) — Methodology Note (Prototype)",
        "POLICY_BRIEF",
        True,
        """Summary Note: Technical documentation of the prototype's Equation 3.1 simulation model.

Section 1 — Model Inputs.
The Agricultural-to-Urban Land Diversion Probability model combines four parcel-level indicators: multi-year NDVI vegetation change, distance to nearest major infrastructure corridor, circle-rate variance, and canal irrigation access.

Section 2 — Advisory Interpretation.
Default coefficients are illustrative prototype parameters intended for scenario testing and sensitivity analysis, not empirically calibrated forecasts.""",
    ),
    (
        "Dispute Hazard Index (Eq. 3.2) — Internal Methodology Note (Prototype)",
        "POLICY_BRIEF",
        False,
        """Summary Note: Internal documentation of the prototype's Equation 3.2 Dispute Hazard Index (DHI).

Section 1 — Risk Factors.
DHI aggregates three weighted components per parcel: pending litigation density (pending court cases divided by parcel area), an unverified cadastral boundary indicator, and ownership fragmentation measured as ln(1 + owner_count).

Section 2 — Role-Based Access.
Detailed court case numbers are restricted to authorized government officials and policymakers; aggregate indicators are shown to researchers and hidden from public users.""",
    ),
    (
        "Responsible AI & Data Governance Protocol (Prototype)",
        "POLICY_BRIEF",
        True,
        """Summary Note: Governance guidelines implemented in the prototype.

Section 1 — Advisory Decision Support Mandate.
All simulation scores generated by this platform are advisory estimates to support evidence-based policy evaluation. They do not constitute executive or judicial determinations and require human-in-the-loop review.

Section 2 — Privacy & PII Redaction.
Documents uploaded to the search index pass through automated regex-based redaction for phone numbers, email addresses, and sensitive personal identifiers prior to chunking and embedding.""",
    ),
]

DEMO_DATASETS = [
    ("Indore Rau Cadastral Polygons (Mock)", "MP BhuNaksha (Mock)", "GeoJSON", "datasets/indore_rau_parcels.geojson", b"mock-geojson-indore-rau-v1"),
    ("Sentinel-2 NDVI 36-Month Composite (Mock)", "ISRO Bhuvan (Mock)", "GeoTIFF", "datasets/indore_ndvi_2023_2026.tif", b"mock-geotiff-ndvi-indore-v1"),
    ("RCCMS Pending Litigation Extract (Mock)", "e-Courts / RCCMS (Mock)", "CSV", "datasets/rccms_indore_cases.csv", b"ulpin,case_number,status\n23000000000001,MOCK/2024/001,PENDING\n"),
]

DEMO_WORKSPACES = [
    ("Indore Bypass Corridor Acquisition Study (Mock)", "Evaluating Dispute Hazard Index (DHI) and litigation hotspots along the Rau-Indore peri-urban corridor."),
    ("Peri-Urban Agricultural Diversion Audit (Mock)", "Exploring NDVI trends, circle-rate shifts, and infrastructure proximity on mock farmland parcels."),
    ("RFCTLARR 2013 Compliance & SIA Sandbox (Mock)", "Cross-referencing summary SIA notes with district-level mock parcel records."),
]


def seed() -> None:
    with SyncSessionLocal() as db:
        users = {
            r["email"]: r["user_id"]
            for r in db.execute(text("SELECT user_id, email FROM users")).mappings().all()
        }
        pol_id = users.get("policy@demo.in")
        res_id = users.get("researcher@demo.in")
        off_id = users.get("official@demo.in")

        parcels_added = 0
        for (
            ulpin, label, village, survey, land_use, area, owners,
            verified, dispute, ndvi, dist_km, circle_var, canal,
            lon, lat, dx, dy,
        ) in EXTRA_PARCELS:
            wkt = (
                f"POLYGON(({lon} {lat}, {lon} {lat + dy}, "
                f"{lon + dx} {lat + dy}, {lon + dx} {lat}, {lon} {lat}))"
            )
            res = db.execute(
                text(
                    """
                    INSERT INTO land_parcels (
                        ulpin, label, state_code, district, village, survey_number,
                        land_use, area_hectares, owner_count, cadastral_verified,
                        dispute_flag, ndvi_degradation, dist_infra_km,
                        circle_rate_var_pct, canal_irrigation, geometry
                    ) VALUES (
                        :ulpin, :label, 'MP', 'Indore', :village, :survey,
                        :land_use, :area, :owners, :verified,
                        :dispute, :ndvi, :dist_km,
                        :circle_var, :canal, ST_GeomFromText(:wkt, 4326)
                    )
                    ON CONFLICT (ulpin) DO NOTHING
                    """
                ),
                {
                    "ulpin": ulpin, "label": label, "village": village, "survey": survey,
                    "land_use": land_use, "area": area, "owners": owners, "verified": verified,
                    "dispute": dispute, "ndvi": ndvi, "dist_km": dist_km,
                    "circle_var": circle_var, "canal": canal, "wkt": wkt,
                },
            )
            parcels_added += res.rowcount or 0

        parcel_map = {
            r["ulpin"]: r["parcel_id"]
            for r in db.execute(text("SELECT parcel_id, ulpin FROM land_parcels")).mappings().all()
        }
        cases_added = 0
        for ulpin, case_no, court_name, status_val, fdate in EXTRA_CASES:
            pid = parcel_map.get(ulpin)
            if not pid:
                continue
            exists = db.execute(
                text("SELECT 1 FROM court_cases WHERE case_number = :c"),
                {"c": case_no},
            ).scalar_one_or_none()
            if exists is None:
                db.execute(
                    text(
                        """
                        INSERT INTO court_cases (parcel_id, case_number, court_name, status, filing_date)
                        VALUES (:pid, :c, :cn, :st, :fd)
                        """
                    ),
                    {"pid": pid, "c": case_no, "cn": court_name, "st": status_val, "fd": fdate},
                )
                cases_added += 1

        docs_added = 0
        for title, doc_type, is_public, body in DEMO_DOCUMENTS:
            exists = db.execute(
                text("SELECT 1 FROM documents WHERE title = :t"),
                {"t": title},
            ).scalar_one_or_none()
            if exists is not None:
                continue
            chunks = chunk_text(body, target_words=250, overlap_words=40)
            vectors, model_name = embed_texts([c.content for c in chunks])
            doc = Document(
                title=title,
                doc_type=doc_type,
                is_public=is_public,
                doc_metadata={"seeded": True, "is_summary": True, "embedding_model": model_name},
                uploaded_by=res_id,
            )
            db.add(doc)
            db.flush()
            for c, vec in zip(chunks, vectors):
                db.add(
                    DocumentChunk(
                        doc_id=doc.doc_id,
                        chunk_index=c.chunk_index,
                        section_ref=c.section_ref,
                        content=c.content,
                        embedding=vec,
                        embedding_model=model_name,
                    )
                )
            docs_added += 1

        datasets_added = 0
        for name, source, fmt, obj_key, payload in DEMO_DATASETS:
            digest = compute_sha256(payload)
            exists = db.execute(
                text("SELECT 1 FROM datasets WHERE sha256 = :s"),
                {"s": digest},
            ).scalar_one_or_none()
            if exists is not None:
                continue
            db.add(
                Dataset(
                    name=name,
                    source=source,
                    format=fmt,
                    object_key=obj_key,
                    sha256=digest,
                    uploaded_by=res_id,
                )
            )
            datasets_added += 1

        ws_added = 0
        if pol_id and res_id and off_id:
            for ws_name, ws_desc in DEMO_WORKSPACES:
                exists = db.execute(
                    text("SELECT 1 FROM workspaces WHERE name = :n"),
                    {"n": ws_name},
                ).scalar_one_or_none()
                if exists is not None:
                    continue
                ws_id = db.execute(
                    text(
                        """
                        INSERT INTO workspaces (name, description, owner_id)
                        VALUES (:n, :d, :o)
                        RETURNING workspace_id
                        """
                    ),
                    {"n": ws_name, "d": ws_desc, "o": pol_id},
                ).scalar_one()
                for uid, mrole in [(pol_id, "OWNER"), (res_id, "EDITOR"), (off_id, "VIEWER")]:
                    db.execute(
                        text(
                            """
                            INSERT INTO workspace_members (workspace_id, user_id, member_role)
                            VALUES (:w, :u, :r)
                            ON CONFLICT DO NOTHING
                            """
                        ),
                        {"w": ws_id, "u": uid, "r": mrole},
                    )
                ws_added += 1

        runs_added = 0
        if pol_id:
            existing_runs = db.execute(
                text("SELECT COUNT(*) FROM simulation_runs WHERE user_id = :u"),
                {"u": pol_id},
            ).scalar_one()
            if int(existing_runs) == 0:
                sample_rows = db.execute(
                    text(
                        """
                        SELECT
                            p.parcel_id, p.ulpin, p.area_hectares, p.owner_count,
                            p.cadastral_verified, p.ndvi_degradation, p.dist_infra_km,
                            p.circle_rate_var_pct, p.canal_irrigation,
                            COUNT(c.case_id) FILTER (WHERE c.status = 'PENDING') AS pending_cases
                        FROM land_parcels p
                        LEFT JOIN court_cases c ON c.parcel_id = p.parcel_id
                        WHERE p.ulpin IN ('23000000000001', '23000000000002', '23000000000003')
                        GROUP BY p.parcel_id
                        ORDER BY p.ulpin ASC
                        """
                    )
                ).mappings().all()
                sample_list = [dict(r) for r in sample_rows]
                if sample_list:
                    now = datetime.now(timezone.utc)
                    dhi_res = compute_dhi(sample_list)
                    div_res = compute_diversion(sample_list)
                    for model_name, params_obj, res_obj in [
                        ("DHI", {"parcel_ulpins": [p["ulpin"] for p in sample_list], "weights": {"w1": 0.5, "w2": 0.3, "w3": 0.2}}, dhi_res),
                        ("DIVERSION", {"parcel_ulpins": [p["ulpin"] for p in sample_list], "coefficients": {"b0": -2.0, "b1": 3.0, "b2": 2.0, "b3": 0.02, "b4": 1.5}}, div_res),
                    ]:
                        run_id = db.execute(
                            text(
                                """
                                INSERT INTO simulation_runs (user_id, model, status, parameters, result, finished_at)
                                VALUES (:u, :m, 'SUCCEEDED', CAST(:p AS jsonb), CAST(:r AS jsonb), :f)
                                RETURNING run_id
                                """
                            ),
                            {
                                "u": pol_id,
                                "m": model_name,
                                "p": json.dumps(params_obj),
                                "r": json.dumps(res_obj),
                                "f": now,
                            },
                        ).scalar_one()
                        for p in sample_list:
                            db.execute(
                                text("INSERT INTO run_parcels (run_id, parcel_id) VALUES (:r, :p) ON CONFLICT DO NOTHING"),
                                {"r": run_id, "p": p["parcel_id"]},
                            )
                        runs_added += 1

        # Phase A: Ensure EVERY demo parcel has DEMO-labelled NDVI history (2021-2025)
        # and explicit verification_status / is_demo / data_source labels (A, B, C untouched).
        all_demo_parcels = db.execute(
            text(
                """
                SELECT parcel_id, ulpin, land_use, cadastral_verified, COALESCE(ndvi_degradation, 0.15) AS ndvi_deg
                FROM land_parcels
                WHERE COALESCE(is_demo, TRUE) = TRUE
                """
            )
        ).mappings().all()
        ndvi_rows_added = 0
        for p in all_demo_parcels:
            base_ndvi = 0.62 if p["land_use"] == "AGRICULTURAL" else 0.44 if p["land_use"] == "FOREST_BUFFER" else 0.28
            step = max(0.0, float(p["ndvi_deg"])) / 4.0
            for idx, yr in enumerate((2021, 2022, 2023, 2024, 2025)):
                val = round(max(0.02, min(0.95, base_ndvi - idx * step)), 4)
                res = db.execute(
                    text(
                        """
                        INSERT INTO parcel_ndvi_history (parcel_id, year, ndvi_mean, land_use, data_source, is_demo)
                        VALUES (:pid, :yr, :val, :lu, 'DEMO', TRUE)
                        ON CONFLICT (parcel_id, year) DO NOTHING
                        """
                    ),
                    {"pid": p["parcel_id"], "yr": yr, "val": val, "lu": p["land_use"]},
                )
                if res.rowcount:
                    ndvi_rows_added += 1

        db.execute(
            text(
                """
                UPDATE land_parcels
                SET verification_status = CASE
                    WHEN cadastral_verified THEN 'DEMO_VERIFIED'
                    ELSE 'DEMO_UNVERIFIED'
                END
                WHERE COALESCE(is_demo, TRUE) = TRUE
                  AND (verification_status IS NULL OR verification_status = '')
                """
            )
        )

        db.commit()
        print(
            f"Demo seed complete: +{parcels_added} parcels, +{cases_added} court cases, "
            f"+{ndvi_rows_added} DEMO NDVI history rows, +{docs_added} summary documents, "
            f"+{datasets_added} datasets, +{ws_added} workspaces, +{runs_added} simulation runs."
        )


if __name__ == "__main__":
    seed()
