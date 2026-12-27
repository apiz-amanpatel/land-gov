"""Idempotently restore all 9 public policy summaries and register REAL datasets with authentic SHA-256 hashes.

Usage:
    docker compose exec -T backend python -m app.scripts.restore_library_and_datasets
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from sqlalchemy import text

from app.core.database import SyncSessionLocal
from app.models.document import Dataset, Document, DocumentChunk
from app.services.chunking import chunk_text
from app.services.embeddings import embed_texts

EXTRA_PUBLIC_SUMMARIES = [
    (
        "RFCTLARR Act 2013",
        "LEGAL_ACT",
        """Summary Note: Reference brief on the Right to Fair Compensation and Transparency in Land Acquisition, Rehabilitation and Resettlement Act, 2013 (not official Gazette text).

Section 4 — Social Impact Assessment (SIA).
Mandates consultation with local self-government institutions and an independent Social Impact Assessment before acquiring land for public purpose.

Section 26 — Determination of Market Value.
Base market value uses the higher of the minimum guideline/circle value or average sale price of similar land in the vicinity, multiplied by statutory rural/urban factors and 100% solatium.

Section 31 — Rehabilitation and Resettlement Award.
Sets out statutory entitlements, compensation timelines, and safeguards for displaced and affected families.""",
    ),
    (
        "DILRMP Verification Guidelines",
        "POLICY_BRIEF",
        """Summary Note: Operational overview of Digital India Land Records Modernization Programme (DILRMP) cadastral verification steps (academic summary).

Section 1 — Spatial-Textual Integration.
Verification links geo-referenced cadastral parcel polygons (Bhunaksha / WebGIS) with textual Record of Rights (RoR / Khasra / B-1) using a single 14-character ULPIN (Bhu-Aadhaar).

Section 2 — Topology & Overlap Checks.
Polygons are stored in EPSG:4326 and checked with PostGIS ST_IsValid and overlap queries prior to marking a parcel verified. Research copies without official certification always carry NOT A CERTIFIED COPY notices.""",
    ),
    (
        "Peri-Urban Agricultural Land Diversion Policy Brief — Indore Corridor",
        "POLICY_BRIEF",
        """Summary Note: Academic policy brief on peri-urban agricultural conversion pressures along the Rau, Bijalpur, Rangwasa, and Hukmakhedi corridors of Indore District (prototype note).

Section 1 — Observed Building Pressure vs. Legal Diversion.
Satellite and building-footprint overlays (Bhuvan SISDP 2016-19 + Google Open Buildings 2023) measure observed physical construction on land previously mapped as farmland. Physical construction is NOT equivalent to legal land diversion orders under MPLRC Section 172.

Section 2 — Policy Levers & Corridor Planning.
Transparent buffer intersection (ST_Buffer + ST_Intersects) over real khasras allows planners to compare alignments across area, farmland exposure, building pressure, and role-masked litigation before committing acquisition awards.""",
    ),
    (
        "Responsible AI Protocol for Land DSS",
        "POLICY_BRIEF",
        """Summary Note: Responsible AI and governance safeguards enforced across the Indore Land Governance Decision Support System (academic prototype).

Section 1 — Leakage Prevention & Honest Baselines.
Predictive models exclude outcome-leaking fields and evaluate on purged temporal splits. Where simple historical state+sector rates outperform ML on held-out AUC, the platform serves the historical rate instead of forcing ML.

Section 2 — Zero-PII & DPDP Alignment.
No owner names, contact numbers, emails, or party identifiers are stored in cadastral_fields or accepted by CSV importers (enforced via PiiColumnError). All public outputs state NOT A CERTIFIED COPY and preserve mandatory human-in-the-loop review.""",
    ),
    (
        "RFCTLARR Act 2013 Demo Brief",
        "POLICY_BRIEF",
        """Summary Note: Concise walkthrough brief illustrating how RFCTLARR Act 2013 compensation parameters map to the platform's Policy Simulation Sandbox (demonstration summary, not legal advice).

Section 1 — Multiplier & Solatium Example.
For illustrative policy scenarios around Indore, acquisition cost combines parcel area, area-specific baseline guideline value, circle-rate multiplier, statutory compensation multiplier (1.0x–4.0x), zoning factor, and 100% solatium (2.0x).

Section 2 — Uncertainty & Evidence Trail.
Every simulation displays a +/-15% uncertainty band, explicit formula breakdown, statutory assumptions, and REAL vs DEMO provenance badges.""",
    ),
]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def restore() -> None:
    app_root = Path(__file__).resolve().parents[1]  # /srv/app or backend/app
    repo_candidates = [app_root.parents[1] / "data", Path("/tmp/real_data_stage")]

    def find_file(rel_field: str | None = None, data_name: str | None = None) -> Path | None:
        if rel_field:
            p = app_root / "field_data" / rel_field
            if p.exists():
                return p
        if data_name:
            for base in repo_candidates:
                p = base / data_name
                if p.exists():
                    return p
        return None

    real_file_specs = [
        (
            "Indore Real Khasra Boundaries (62,527 Fields)",
            "MP Bhulekh WebGIS via ramSeraph/indian_cadastrals (Research Copy, Zero PII)",
            "CSV.GZ",
            "backend/app/field_data/indore_parcels.csv.gz",
            find_file(rel_field="indore_parcels.csv.gz"),
        ),
        (
            "Official IGRMP Indore Guideline Rates (FY 2026-27)",
            "MP IGR / SAMPADA Public PDF 2026-2027_C_Indore_EN.pdf (9 Villages, Zero PII)",
            "CSV",
            "backend/app/field_data/igrmp_indore_rates.csv",
            find_file(rel_field="igrmp_indore_rates.csv"),
        ),
        (
            "PARIVESH MP Environmental Clearances (12,136 Rows)",
            "MoEFCC PARIVESH via planemad/india-environmental-approvals (ODbL 1.0)",
            "CSV",
            "data/parivesh_mp.csv",
            find_file(data_name="parivesh_mp.csv"),
        ),
        (
            "Indore 35-Year Daily Climate Archive (1991-2025)",
            "Open-Meteo ERA5 Reanalysis (CC BY 4.0)",
            "CSV",
            "data/indore_climate_1991_2025.csv",
            find_file(data_name="indore_climate_1991_2025.csv"),
        ),
        (
            "NOAA ENSO Index — ONI",
            "NOAA Physical Sciences Laboratory (Public Domain)",
            "TXT",
            "data/noaa_oni.txt",
            find_file(data_name="noaa_oni.txt"),
        ),
        (
            "NOAA ENSO Index — Nino 3.4",
            "NOAA Physical Sciences Laboratory (Public Domain)",
            "TXT",
            "data/noaa_nino34.txt",
            find_file(data_name="noaa_nino34.txt"),
        ),
    ]

    with SyncSessionLocal() as db:
        res_id = db.execute(
            text("SELECT user_id FROM users WHERE email = 'researcher@demo.in'")
        ).scalar_one_or_none()

        # 1. Restore missing public policy summaries with indexed chunks
        docs_added = 0
        for title, doc_type, body in EXTRA_PUBLIC_SUMMARIES:
            exists = db.execute(
                text("SELECT doc_id FROM documents WHERE title = :t LIMIT 1"),
                {"t": title},
            ).scalar_one_or_none()
            if exists is not None:
                db.execute(
                    text("UPDATE documents SET is_public = TRUE WHERE doc_id = :id"),
                    {"id": exists},
                )
                continue
            chunks = chunk_text(body, target_words=250, overlap_words=40)
            vectors, model_name = embed_texts([c.content for c in chunks])
            doc = Document(
                title=title,
                doc_type=doc_type,
                is_public=True,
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

        # 2. Register real datasets with authentic SHA-256 hashes (is_demo = FALSE)
        ds_upserted = 0
        ds_missing: list[str] = []
        for name, source, fmt, obj_key, fpath in real_file_specs:
            if fpath is None:
                ds_missing.append(obj_key)
                continue
            digest = _sha256_file(fpath)
            existing = db.execute(
                text("SELECT dataset_id FROM datasets WHERE sha256 = :s OR name = :n LIMIT 1"),
                {"s": digest, "n": name},
            ).scalar_one_or_none()
            if existing is not None:
                db.execute(
                    text(
                        """
                        UPDATE datasets
                        SET name = :n, source = :src, format = :fmt,
                            object_key = :ok, sha256 = :s, is_demo = FALSE
                        WHERE dataset_id = :id
                        """
                    ),
                    {"id": existing, "n": name, "src": source, "fmt": fmt, "ok": obj_key, "s": digest},
                )
            else:
                db.execute(
                    text(
                        """
                        INSERT INTO datasets (name, source, format, object_key, sha256, is_demo, uploaded_by)
                        VALUES (:n, :src, :fmt, :ok, :s, FALSE, :uid)
                        """
                    ),
                    {"n": name, "src": source, "fmt": fmt, "ok": obj_key, "s": digest, "uid": res_id},
                )
            ds_upserted += 1

        pub_doc_count = int(db.execute(text("SELECT COUNT(*) FROM documents WHERE is_public = TRUE")).scalar() or 0)
        real_ds_count = int(db.execute(text("SELECT COUNT(*) FROM datasets WHERE is_demo = FALSE")).scalar() or 0)
        db.commit()

        print(
            f"Restore complete: +{docs_added} docs added ({pub_doc_count} public total), "
            f"{ds_upserted} REAL datasets upserted ({real_ds_count} REAL total in DB), "
            f"missing files={ds_missing}"
        )


if __name__ == "__main__":
    restore()
