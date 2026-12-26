"""Idempotent demo data seeder for team review.

Adds 15 additional mock parcels around Rau, Indore (keeping the original 3
parcels A, B, C untouched so DHI=1.898 remains intact), court cases,
5 indexed policy/legal summary documents, 3 datasets, 3 collaborative
workspaces, and 2 completed simulation runs.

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
    # (ulpin, label, village, survey, land_use, area, owners, verified, dispute, ndvi, dist_km, circle_var, canal, lon, lat, dx, dy)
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
        "RFCTLARR Act 2013 — Social Impact Assessment & Consent (Demo Brief)",
        "LEGAL_ACT",
        True,
        """Section 4 Preparation of Social Impact Assessment study.
Whenever the appropriate Government intends to acquire land for a public purpose, it shall consult the concerned Panchayat, Municipality, or Municipal Corporation at village or ward level and carry out a Social Impact Assessment (SIA) study in consultation with them. The SIA study evaluates whether the proposed acquisition serves a public purpose, estimates affected families and displaced households, and assesses impacts on public properties, livelihoods, and common property resources.

Section 2 Consent of Affected Families.
For Public-Private Partnership (PPP) projects, prior consent of at least 70 percent of affected families is required. For private company acquisitions for public purpose, prior consent of at least 80 percent of affected families is mandatory before proceeding with land acquisition.

Section 31 Rehabilitation and Resettlement Award by Collector.
The Collector shall pass a Rehabilitation and Resettlement Award for each affected family in terms of the entitlements provided in the Second Schedule, including housing, land-for-land or annuity options, and subsistence grants.

Section 101 Return of Unutilised Land.
When any land acquired under this Act remains unutilised for a period of five years from the date of taking over possession, the same shall be returned to the original owner or owners or their legal heirs, or to the Land Bank of the appropriate Government.""",
    ),
    (
        "DILRMP & Bhu-Aadhaar (ULPIN) Cadastral Verification Guidelines",
        "POLICY_BRIEF",
        True,
        """Section 1 Unique Land Parcel Identification Number (ULPIN).
Bhu-Aadhaar or ULPIN is a 14-digit alpha-numeric unique identifier generated for every land parcel based on the longitude and latitude coordinates of its polygon vertices. It follows Electronic Commerce Code Management Association (ECCMA) standards and Open Geospatial Consortium (OGC) geometry norms.

Section 2 Cadastral Verification and Boundary Integrity.
Geo-referenced cadastral maps (BhuNaksha) must be reconciled with textual Record of Rights (RoR / Jamabandi) databases. Unverified boundaries carry elevated dispute risk during highway and industrial corridor acquisition. Parcels must be stored in EPSG:4326 with validated non-self-intersecting polygon topology.""",
    ),
    (
        "Peri-Urban Agricultural Land Diversion Policy Brief — Indore Corridor",
        "RESEARCH_PAPER",
        True,
        """Section 1 Drivers of Agricultural-to-Urban Diversion.
Empirical analysis of peri-urban corridors around Indore indicates that agricultural parcels within 2 km of national or state highway alignments experience rapid land-use conversion when circle-rate variance exceeds 25 percent and satellite NDVI shows sustained vegetation degradation over 36 months.

Section 2 Protective Role of Canal Irrigation.
Parcels with functional canal irrigation access demonstrate significantly lower diversion probability, preserving multi-crop agricultural productivity and food security. Policy interventions should prioritize buffer zoning around irrigated agricultural belts.""",
    ),
    (
        "Madhya Pradesh Revenue Court & Litigation Risk Assessment Note",
        "CASE_LAW",
        False,
        """Section 1 Litigation Density and Project Delays.
Internal revenue court analysis across Indore district shows that parcels with multiple co-owners (fragmented tenure) and pending partition or title suits in RCCMS account for over 60 percent of infrastructure land acquisition delays. Pre-acquisition Dispute Hazard Index (DHI) screening enables planners to identify high-litigation clusters before issuing Section 11 preliminary notifications.""",
    ),
    (
        "Responsible AI & Data Governance Protocol for Land DSS",
        "POLICY_BRIEF",
        True,
        """Section 1 Advisory Decision Support Mandate.
All predictive scores generated by the Agricultural Diversion Probability model and the Dispute Hazard Index (DHI) are advisory estimates for evidence-based policy evaluation. They do not constitute executive or judicial determinations and require human-in-the-loop review and domain validation.

Section 2 Privacy and PII Anonymization.
Before ingesting administrative or court documents into research sandboxes, personal identifiers including citizen ID numbers, mobile numbers, email addresses, and personal names are redacted in compliance with data protection standards.""",
    ),
]

DEMO_DATASETS = [
    ("Indore Rau Cadastral Polygons (Mock)", "MP BhuNaksha (Mock)", "GeoJSON", "datasets/indore_rau_parcels.geojson", b"mock-geojson-indore-rau-v1"),
    ("Sentinel-2 NDVI 36-Month Composite", "ISRO Bhuvan (Mock)", "GeoTIFF", "datasets/indore_ndvi_2023_2026.tif", b"mock-geotiff-ndvi-indore-v1"),
    ("RCCMS Pending Litigation Extract", "e-Courts / RCCMS (Mock)", "CSV", "datasets/rccms_indore_cases.csv", b"ulpin,case_number,status\n23000000000001,MOCK/2024/001,PENDING\n"),
]

DEMO_WORKSPACES = [
    ("Indore Bypass Corridor Acquisition Study", "Evaluating Dispute Hazard Index (DHI) and litigation hotspots along the Rau–Indore peri-urban corridor."),
    ("Peri-Urban Agricultural Diversion Audit", "Tracking 36-month NDVI degradation, circle-rate shifts, and highway proximity impacts on farmland."),
    ("RFCTLARR 2013 Compliance & SIA Sandbox", "Cross-referencing statutory SIA and consent clauses with district-level parcel records."),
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
                doc_metadata={"seeded": True, "embedding_model": model_name},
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

        db.commit()
        print(
            f"Demo seed complete: +{parcels_added} parcels, +{cases_added} court cases, "
            f"+{docs_added} documents, +{datasets_added} datasets, "
            f"+{ws_added} workspaces, +{runs_added} simulation runs."
        )


if __name__ == "__main__":
    seed()
