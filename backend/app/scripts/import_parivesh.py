"""Import real PARIVESH Madhya Pradesh CSV (ODbL 1.0) into env_projects.

Source: https://github.com/planemad/india-environmental-approvals (csv/Projects_23.csv)
Rules:
- Uses ONLY location fields (District / Sub District / Village), NEVER Organization Street/City/Name.
- Omits personal & company names from stored records (keeps only Organization Legal Status as org_type).
- Normalizes statuses into APPROVED, REJECTED, PENDING, TOR_ONLY, DELISTED_UNKNOWN.
- Marks Indore sub-district pin precision honestly as SUB_DISTRICT_CENTROID (never surveyed parcel point).
"""

import csv
import os
import sys
from datetime import date
from pathlib import Path

import psycopg

SYNC_DATABASE_URL = os.environ.get(
    "SYNC_DATABASE_URL",
    "postgresql://landgov:change-me-local@db:5432/landgov",
).replace("postgresql+psycopg://", "postgresql://")

# Approximate Indore tehsil centroids (EPSG:4326) — tagged SUB_DISTRICT_CENTROID
INDORE_SUBDISTRICT_CENTROIDS: dict[str, tuple[float, float]] = {
    "indore": (75.8577, 22.7196),
    "depalpur": (75.5450, 22.8480),
    "mhow": (75.7627, 22.5524),
    "sawer": (75.9660, 22.9760),
    "sanwer": (75.9660, 22.9760),
    "hatod": (75.7350, 22.7960),
}


def normalize_status(raw: str | None) -> str:
    s = (raw or "").strip().lower()
    if not s or "delisted" in s or "removed" in s or "withdrawn" in s or "pulled back" in s:
        return "DELISTED_UNKNOWN"
    if "rejected" in s or "returned in present form" in s:
        return "REJECTED"
    if "tor granted" in s or "standard tor" in s or "terms of reference" in s:
        return "TOR_ONLY"
    if any(k in s for k in ("ec granted", "stage-ii accorded", "final diversion order", "crz granted", "approval granted", "wildlife granted")) or s == "granted":
        return "APPROVED"
    if any(k in s for k in ("pending", "under examination", "eds raised", "ads raised", "under verification", "referred to", "accepted and referred", "recommend to")):
        return "PENDING"
    return "DELISTED_UNKNOWN"


def _parse_date(val: str | None) -> date | None:
    if not val or not val.strip():
        return None
    try:
        return date.fromisoformat(val.strip()[:10])
    except ValueError:
        return None


def _parse_float(val: str | None) -> float | None:
    if val is None or not str(val).strip():
        return None
    try:
        v = float(str(val).strip())
        return v if v >= 0 else None
    except ValueError:
        return None


def import_parivesh_csv(csv_path: str) -> None:
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"PARIVESH CSV not found: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as f:  # newest application, not file copy time
        snapshot_date = max(d for r in csv.DictReader(f) if (d := _parse_date(r.get("Application Date"))))
    rows_to_insert: list[tuple] = []
    seen_ids: set[str] = set()

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            pid = (row.get("ID") or "").strip()
            if not pid or pid in seen_ids:
                continue
            seen_ids.add(pid)

            district = (row.get("District") or "").strip() or None
            sub_dist = (row.get("Sub District") or "").strip() or None
            village = (row.get("Village") or "").strip() or None
            state = (row.get("State") or "MADHYA PRADESH").strip()

            existing_fl = _parse_float(row.get("Existing Forest Land")) or 0.0
            add_fl = _parse_float(row.get("Additional Forest Land")) or 0.0
            forest_ha = round(existing_fl + add_fl, 4) if (existing_fl or add_fl) else 0.0

            lon = lat = None
            precision = "NONE"
            if district and "indore" in district.lower():
                key = (sub_dist or "").strip().lower()
                if key in INDORE_SUBDISTRICT_CENTROIDS:
                    lon, lat = INDORE_SUBDISTRICT_CENTROIDS[key]
                    precision = "SUB_DISTRICT_CENTROID"
                else:
                    lon, lat = (75.8577, 22.7196)
                    precision = "DISTRICT_CENTROID"

            raw_status = (row.get("Last Visible Status") or "").strip()
            norm_status = normalize_status(raw_status)
            sector = (row.get("Project Category") or row.get("Description") or "Unspecified").strip()[:200]
            category = (row.get("Category") or "").strip()[:40] or None
            org_type = (row.get("Organization Legal Status") or "").strip()[:160] or None

            rows_to_insert.append(
                (
                    pid,
                    (row.get("Proposal Number") or "").strip()[:120] or None,
                    (row.get("Project Name") or "").strip() or None,
                    sector,
                    category,
                    sub_dist[:120] if sub_dist else None,
                    district[:120] if district else None,
                    state[:80],
                    village[:160] if village else None,
                    _parse_float(row.get("Project Land Requirement (Hectares)")),
                    forest_ha,
                    _parse_float(row.get("Total Cost (Lakhs)")),
                    org_type,
                    _parse_date(row.get("Application Date")),
                    _parse_date(row.get("Grant Date")),
                    raw_status[:200] or None,
                    norm_status,
                    lon,
                    lat,
                    precision,
                    (row.get("proposal_url") or "").strip() or None,
                    snapshot_date,
                )
            )

    sql = """
        INSERT INTO env_projects (
            proposal_id, proposal_number, project_name, sector, category,
            sub_district, district, state, village, land_area_ha, forest_area_ha,
            cost_lakhs, org_type, application_date, grant_date, raw_status, status,
            location_geom, location_precision, proposal_url, snapshot_date,
            attribution, licence
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s,
            CASE WHEN %s::double precision IS NOT NULL AND %s::double precision IS NOT NULL
                 THEN ST_SetSRID(ST_MakePoint(%s::double precision, %s::double precision), 4326)
                 ELSE NULL END,
            %s, %s, %s,
            'PARIVESH (MoEFCC) via planemad/india-environmental-approvals', 'ODbL 1.0'
        )
        ON CONFLICT (proposal_id) DO UPDATE SET
            raw_status = EXCLUDED.raw_status,
            status = EXCLUDED.status,
            grant_date = EXCLUDED.grant_date,
            snapshot_date = EXCLUDED.snapshot_date,
            location_geom = EXCLUDED.location_geom,
            location_precision = EXCLUDED.location_precision
    """

    expanded = [
        r[:17] + (r[17], r[18], r[17], r[18]) + r[19:]
        for r in rows_to_insert
    ]

    with psycopg.connect(SYNC_DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.executemany(sql, expanded)
        conn.commit()

    indore_cnt = sum(1 for r in rows_to_insert if r[6] and "indore" in r[6].lower())
    print(f"PARIVESH MP import complete: {len(rows_to_insert)} total rows ({indore_cnt} Indore), snapshot={snapshot_date}, licence=ODbL 1.0.")


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "/data/parivesh_mp.csv"
    import_parivesh_csv(target)
