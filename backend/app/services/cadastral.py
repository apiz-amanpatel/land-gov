"""Shared helpers for real Indore khasra parcels (`cadastral_fields`).

No owner names or personal data exist in `cadastral_fields`.
Court cases (`field_court_cases`) are strictly role-masked:
- PUBLIC and INDUSTRY_EXPERT always see "hidden for your role".
- RESEARCHER, INSTITUTE, POLICYMAKER, GOVT_OFFICIAL see case counts / records when loaded.
"""

from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

SOURCE_ATTRIBUTION = (
    "Boundaries: MP Bhulekh WebGIS via ramSeraph/indian_cadastrals. "
    "Land cover: Bhuvan SISDP 2016-19. "
    "Buildings: Google Open Buildings 2023. "
    "Research copy, not a legal land record."
)

MASKED_ROLES = {"PUBLIC", "INDUSTRY_EXPERT"}

LAND_COVER_LABELS: dict[str, tuple[str, str]] = {
    "ALCLCL01": ("Cropland (Kharif/Single Crop)", "AGRICULTURAL"),
    "ALCLCL02": ("Cropland (Double/Multi Crop)", "AGRICULTURAL"),
    "ALAPAP01": ("Agricultural Plantation", "AGRICULTURAL"),
    "BUURCU01": ("Urban Residential / Core", "RESIDENTIAL"),
    "BUURCU03": ("Urban Mixed Built-up", "PERI_URBAN"),
    "BUURPU01": ("Peri-Urban Built-up", "PERI_URBAN"),
    "BUUROU01": ("Urban Other Built-up", "RESIDENTIAL"),
    "BUUROU02": ("Urban Open / Under Development", "PERI_URBAN"),
    "BUUROU03": ("Urban Recreational / Open", "PERI_URBAN"),
    "BURUHD01": ("Rural High-Density Settlement", "RESIDENTIAL"),
    "BURUVS01": ("Village Settlement", "RESIDENTIAL"),
    "BURUOR04": ("Rural Other Built-up", "PERI_URBAN"),
    "BUIAIA01": ("Industrial Area", "COMMERCIAL"),
    "BUIAIA02": ("Industrial / Storage", "COMMERCIAL"),
    "BUTRTN02": ("Transport / Road Corridor", "PERI_URBAN"),
    "BUTRTN03": ("Transport Facility", "PERI_URBAN"),
    "FRFROF03": ("Open Forest / Scrub", "FOREST_BUFFER"),
    "FRFRCF03": ("Closed Forest", "FOREST_BUFFER"),
    "WLSLSS01": ("Scrub / Wasteland", "WASTELAND"),
    "WLSLDS01": ("Degraded / Sparse Land", "WASTELAND"),
    "WBLPLP01": ("Lake / Pond", "WATERBODY"),
    "WBRSRI01": ("River / Stream", "WATERBODY"),
    "WBCDCD00": ("Canal / Drain", "WATERBODY"),
    "OTMQMQ01": ("Mining / Quarry", "COMMERCIAL"),
    "OTMQMQ02": ("Quarry / Extractive", "COMMERCIAL"),
}


def land_cover_info(code: str | None) -> tuple[str, str]:
    """Return (readable_label, coarse_land_use) for a Bhuvan SISDP code."""
    if not code:
        return ("Unknown", "AGRICULTURAL")
    key = code.strip().upper()
    if key in LAND_COVER_LABELS:
        return LAND_COVER_LABELS[key]
    if key.startswith("AL"):
        return (f"Agricultural ({key})", "AGRICULTURAL")
    if key.startswith("BUIA"):
        return (f"Industrial ({key})", "COMMERCIAL")
    if key.startswith("BUUR"):
        return (f"Urban Built-up ({key})", "PERI_URBAN")
    if key.startswith("BURU"):
        return (f"Rural Built-up ({key})", "RESIDENTIAL")
    if key.startswith("BUTR"):
        return (f"Transport ({key})", "PERI_URBAN")
    if key.startswith("FR"):
        return (f"Forest ({key})", "FOREST_BUFFER")
    if key.startswith("WB"):
        return (f"Waterbody ({key})", "WATERBODY")
    if key.startswith("WL"):
        return (f"Wasteland ({key})", "WASTELAND")
    return (f"Other ({key})", "AGRICULTURAL")


async def has_cadastral_fields(db: AsyncSession) -> bool:
    """Return True if `cadastral_fields` exists and has at least 1 row."""
    exists = (await db.execute(text("SELECT to_regclass('public.cadastral_fields') IS NOT NULL"))).scalar()
    if not exists:
        return False
    one = (await db.execute(text("SELECT 1 FROM cadastral_fields LIMIT 1"))).scalar()
    return one is not None


async def has_table(db: AsyncSession, table_name: str) -> bool:
    return bool(
        (await db.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": f"public.{table_name}"})).scalar()
    )


async def get_dispute_info_for_ulpin(
    db: AsyncSession,
    ulpin: str,
    role: str | None,
) -> dict[str, Any]:
    """Strict role-masked court case lookup against `field_court_cases`."""
    masked = (role is None) or (role in MASKED_ROLES)
    if masked:
        return {
            "cases_masked": True,
            "mask_reason": "hidden for your role",
            "pending_count": None,
            "cases": [],
        }

    if not await has_table(db, "field_court_cases"):
        return {
            "cases_masked": False,
            "mask_reason": None,
            "pending_count": 0,
            "cases": [],
        }

    rows = (
        await db.execute(
            text(
                """
                SELECT case_number, court_name, status, filing_date, outcome, source
                FROM field_court_cases
                WHERE ulpin = :u
                ORDER BY filing_date DESC NULLS LAST
                LIMIT 50
                """
            ),
            {"u": ulpin},
        )
    ).mappings().all()

    return {
        "cases_masked": False,
        "mask_reason": None,
        "pending_count": sum(1 for r in rows if str(r["status"]).upper() == "PENDING"),
        "cases": [
            {
                "case_number": r["case_number"],
                "court_name": r["court_name"],
                "status": r["status"],
                "filing_date": r["filing_date"].isoformat() if r["filing_date"] else None,
                "outcome": r["outcome"],
                "source": r["source"],
            }
            for r in rows
        ],
    }


async def search_cadastral_fields(
    db: AsyncSession,
    *,
    village: str | None = None,
    khasra: str | None = None,
    ulpin: str | None = None,
    limit: int = 25,
) -> list[dict[str, Any]]:
    if not await has_cadastral_fields(db):
        return []

    clauses: list[str] = ["1=1"]
    params: dict[str, Any] = {"limit": limit}
    if village and village.strip():
        clauses.append("(LOWER(village) LIKE LOWER(:v) OR LOWER(tehsil) LIKE LOWER(:v))")
        params["v"] = f"%{village.strip()}%"
    if khasra and khasra.strip():
        clauses.append("LOWER(khasra_no) LIKE LOWER(:k)")
        params["k"] = f"%{khasra.strip()}%"
    if ulpin and ulpin.strip():
        clauses.append("LOWER(ulpin) LIKE LOWER(:u)")
        params["u"] = f"%{ulpin.strip()}%"

    rows = (
        await db.execute(
            text(
                f"""
                SELECT
                    field_id, ulpin, khasra_no, village_code, village, tehsil,
                    land_cover_2016_19, area_ha, building_share_2023, pressure,
                    ST_AsGeoJSON(geometry, 6) AS geom_json
                FROM cadastral_fields
                WHERE {' AND '.join(clauses)}
                ORDER BY
                    CASE WHEN LOWER(village) = LOWER(COALESCE(:exact_v, '')) THEN 0
                         WHEN LOWER(village) LIKE LOWER(COALESCE(:like_v, '')) THEN 1
                         ELSE 2 END,
                    CASE WHEN LOWER(COALESCE(khasra_no, '')) = LOWER(COALESCE(:exact_k, '')) THEN 0 ELSE 1 END,
                    village, khasra_no
                LIMIT :limit
                """
            ),
            {
                **params,
                "exact_v": village.strip() if village else None,
                "like_v": f"%{village.strip()}%" if village else None,
                "exact_k": khasra.strip() if khasra else None,
            },
        )
    ).mappings().all()
    return [dict(r) for r in rows]


async def get_cadastral_field_report(
    db: AsyncSession,
    *,
    ulpin: str | None = None,
    village: str | None = None,
    khasra: str | None = None,
    role: str | None = None,
) -> dict[str, Any] | None:
    """Build a full real khasra report from `cadastral_fields` + real open context layers."""
    if not await has_cadastral_fields(db):
        return None

    clauses: list[str] = []
    params: dict[str, Any] = {}
    if ulpin and ulpin.strip():
        clauses.append("cf.ulpin = :u")
        params["u"] = ulpin.strip()
    else:
        if village and village.strip():
            clauses.append("(LOWER(cf.village) LIKE LOWER(:v) OR LOWER(cf.tehsil) LIKE LOWER(:v))")
            params["v"] = f"%{village.strip()}%"
        if khasra and khasra.strip():
            clauses.append("LOWER(cf.khasra_no) LIKE LOWER(:k)")
            params["k"] = f"%{khasra.strip()}%"
    if not clauses:
        return None

    row = (
        await db.execute(
            text(
                f"""
                SELECT
                    cf.field_id, cf.ulpin, cf.khasra_no, cf.village_code, cf.village, cf.tehsil,
                    cf.land_cover_2016_19, cf.area_ha, cf.building_share_2023, cf.pressure,
                    ST_Y(ST_PointOnSurface(cf.geometry)) AS lat,
                    ST_X(ST_PointOnSurface(cf.geometry)) AS lon,
                    ST_AsGeoJSON(cf.geometry, 6) AS geom_json
                FROM cadastral_fields cf
                WHERE {' AND '.join(clauses)}
                ORDER BY
                    CASE WHEN LOWER(cf.village) = LOWER(COALESCE(:exact_v, '')) THEN 0
                         WHEN LOWER(cf.village) LIKE LOWER(COALESCE(:like_v, '')) THEN 1
                         ELSE 2 END,
                    CASE WHEN LOWER(COALESCE(cf.khasra_no, '')) = LOWER(COALESCE(:exact_k, '')) THEN 0 ELSE 1 END,
                    cf.field_id
                LIMIT 1
                """
            ),
            {
                **params,
                "exact_k": khasra.strip() if khasra else None,
                "exact_v": village.strip() if village else None,
                "like_v": f"%{village.strip()}%" if village else None,
            },
        )
    ).mappings().first()

    if not row:
        return None

    lc_label, coarse_use = land_cover_info(row["land_cover_2016_19"])
    area_ha = float(row["area_ha"] or 0.0)
    area_sqm = round(area_ha * 10000.0, 1)
    building_share = float(row["building_share_2023"] or 0.0)
    pressure = float(row["pressure"]) if row["pressure"] is not None else None
    lat = float(row["lat"]) if row["lat"] is not None else None
    lon = float(row["lon"]) if row["lon"] is not None else None

    disputes = await get_dispute_info_for_ulpin(db, str(row["ulpin"] or ""), role)

    # Latest real Sentinel-2 NDVI for the village (or tehsil fallback)
    ndvi_obs = (
        await db.execute(
            text(
                """
                SELECT scene_id, image_date, cloud_cover_pct, ndvi_mean, ndvi_min, ndvi_max, pixel_count, is_demo
                FROM parcel_ndvi_observations
                WHERE LOWER(village) = LOWER(:v) OR LOWER(village) = LOWER(:t)
                ORDER BY CASE WHEN LOWER(village) = LOWER(:v) THEN 0 ELSE 1 END, image_date DESC
                LIMIT 1
                """
            ),
            {"v": row["village"], "t": row["tehsil"]},
        )
    ).mappings().first()

    # Latest real climate observation
    climate_rows = (
        await db.execute(
            text(
                """
                SELECT observed_date, temp_max_c, temp_min_c, precipitation_mm, data_source, is_demo
                FROM indore_climate_observations
                ORDER BY observed_date DESC
                LIMIT 7
                """
            )
        )
    ).mappings().all()

    # Nearby real OSM infrastructure (within 1,500 m)
    nearby_infra = (
        await db.execute(
            text(
                """
                SELECT layer_type, name, is_mock, distance_m
                FROM (
                    SELECT DISTINCT ON (sl.layer_type, LOWER(COALESCE(sl.name, '')))
                        sl.layer_type, sl.name, sl.is_mock,
                        ROUND(ST_Distance(ST_PointOnSurface(cf.geometry)::geography, sl.geometry::geography)::numeric, 0) AS distance_m
                    FROM cadastral_fields cf, spatial_layers sl
                    WHERE cf.field_id = :fid
                      AND sl.is_mock = FALSE
                      AND ST_DWithin(ST_PointOnSurface(cf.geometry)::geography, sl.geometry::geography, 1500)
                    ORDER BY sl.layer_type, LOWER(COALESCE(sl.name, '')), distance_m ASC
                ) dedup
                ORDER BY distance_m ASC
                LIMIT 8
                """
            ),
            {"fid": row["field_id"]},
        )
    ).mappings().all()

    # Nearby PARIVESH environmental proposals in the same tehsil/district
    nearby_env_projects = []
    if await has_table(db, "env_projects"):
        nearby_env_projects = (
            await db.execute(
                text(
                    """
                    SELECT project_name, proposal_number, sector, status, sub_district, land_area_ha, application_date
                    FROM env_projects
                    WHERE LOWER(district) LIKE '%indore%'
                      AND (LOWER(COALESCE(sub_district, '')) LIKE LOWER(:t) OR LOWER(COALESCE(sub_district, '')) LIKE LOWER(:v))
                    ORDER BY application_date DESC NULLS LAST
                    LIMIT 5
                    """
                ),
                {"t": f"%{row['tehsil']}%", "v": f"%{row['village']}%"},
            )
        ).mappings().all()

    # Nearby pilot projects (innovation_programs)
    nearby_pilots = (
        await db.execute(
            text(
                """
                SELECT ip.title, ip.program_type, ip.village, ip.status, ip.is_demo,
                       ROUND(ST_Distance(ST_PointOnSurface(cf.geometry)::geography, ip.pilot_geom::geography)::numeric, 0) AS distance_m
                FROM cadastral_fields cf, innovation_programs ip
                WHERE cf.field_id = :fid
                  AND ip.pilot_geom IS NOT NULL
                  AND ST_DWithin(ST_PointOnSurface(cf.geometry)::geography, ip.pilot_geom::geography, 5000)
                ORDER BY distance_m ASC
                LIMIT 5
                """
            ),
            {"fid": row["field_id"]},
        )
    ).mappings().all()

    # Related public legal documents
    is_public = (role is None) or (role == "PUBLIC")
    pub_sql = "WHERE is_public = TRUE" if is_public else ""
    docs = (
        await db.execute(
            text(
                f"""
                SELECT doc_id::text AS doc_id, title, doc_type
                FROM documents
                {pub_sql}
                ORDER BY created_at DESC
                LIMIT 5
                """
            )
        )
    ).mappings().all()

    pressure_txt_en = (
        f"Building pressure score is {pressure * 100:.1f} / 100 (relative likelihood similar 2016-19 farmland had buildings by 2023; NOT a legal diversion status)."
        if pressure is not None
        else "Building pressure score is not assigned because this field was not mapped as farmland in 2016-19."
    )
    pressure_txt_hi = (
        f"भवन दबाव स्कोर {pressure * 100:.1f} / 100 है (यह 2016-19 की कृषि भूमि पर 2023 तक निर्माण होने का संकेत है; यह कानूनी डायवर्जन स्थिति नहीं है)।"
        if pressure is not None
        else "भवन दबाव स्कोर उपलब्ध नहीं है क्योंकि यह भूखंड 2016-19 में कृषि भूमि के रूप में दर्ज नहीं था।"
    )

    court_txt_en = disputes["mask_reason"] or f"{disputes['pending_count']} pending"
    summary_en = (
        f"Real Indore khasra {row['khasra_no']} in {row['village']} (Tehsil {row['tehsil']}, ULPIN {row['ulpin']}) "
        f"covers {area_ha:.4f} ha ({area_sqm:,.0f} sq.m). Bhuvan SISDP 2016-19 land cover: {lc_label} ({row['land_cover_2016_19']}). "
        f"Google Open Buildings 2023 covers {building_share * 100:.1f}% of this parcel. {pressure_txt_en} "
        f"Owner names are not stored in this research copy. Court cases: {court_txt_en}."
    )
    summary_hi = (
        f"इंदौर जिले के ग्राम {row['village']} (तहसील {row['tehsil']}) में वास्तविक खसरा {row['khasra_no']} "
        f"(ULPIN {row['ulpin']}) का क्षेत्रफल {area_ha:.4f} हेक्टेयर ({area_sqm:,.0f} वर्ग मीटर) है। "
        f"भुवन SISDP 2016-19 भूमि आवरण: {lc_label} ({row['land_cover_2016_19']})। "
        f"Google Open Buildings 2023 के अनुसार {building_share * 100:.1f}% क्षेत्र पर भवन मौजूद हैं। {pressure_txt_hi} "
        f"इस शोध प्रति में मालिक के नाम संग्रहीत नहीं हैं।"
    )

    return {
        "source_table": "cadastral_fields",
        "notice": "Academic research copy — not an official legal land record. Owner names are not stored.",
        "parcel": {
            "ulpin": row["ulpin"],
            "village": row["village"],
            "village_code": row["village_code"],
            "tehsil": row["tehsil"],
            "district": "Indore",
            "state_code": "MP",
            "khasra_number": row["khasra_no"],
            "land_use": coarse_use,
            "land_cover_2016_19": row["land_cover_2016_19"],
            "land_cover_label": lc_label,
            "area_hectares": round(area_ha, 4),
            "area_sqm": area_sqm,
            "building_share_2023": round(building_share, 4),
            "pressure": round(pressure, 4) if pressure is not None else None,
            "centroid": {"lat": round(lat, 6), "lon": round(lon, 6)} if lat is not None and lon is not None else None,
            "owner_count": None,
            "cadastral_verified": True,
            "verification_status": "RESEARCH_COPY",
            "data_source": SOURCE_ATTRIBUTION,
            "is_demo": False,
            "badge": "REAL",
            "ndvi_degradation": None,
            "dist_infra_km": round(float(nearby_infra[0]["distance_m"]) / 1000.0, 3) if nearby_infra else None,
            "circle_rate_var_pct": None,
            "canal_irrigation": None,
        },
        "geometry": json.loads(row["geom_json"]),
        "disputes": disputes,
        "elevation_and_climate": {
            "elevation_m": None,
            "flood_risk_band": None,
            "elevation_source": None,
            "latest_climate": {
                "observed_date": climate_rows[0]["observed_date"].isoformat(),
                "temp_max_c": float(climate_rows[0]["temp_max_c"]) if climate_rows[0]["temp_max_c"] is not None else None,
                "temp_min_c": float(climate_rows[0]["temp_min_c"]) if climate_rows[0]["temp_min_c"] is not None else None,
                "precipitation_mm": float(climate_rows[0]["precipitation_mm"]) if climate_rows[0]["precipitation_mm"] is not None else None,
                "source": climate_rows[0]["data_source"],
                "badge": "DEMO" if climate_rows[0]["is_demo"] else "REAL",
            }
            if climate_rows
            else None,
        },
        "climate_recent": [
            {
                "observed_date": r["observed_date"].isoformat(),
                "temp_max_c": float(r["temp_max_c"]) if r["temp_max_c"] is not None else None,
                "temp_min_c": float(r["temp_min_c"]) if r["temp_min_c"] is not None else None,
                "precipitation_mm": float(r["precipitation_mm"]) if r["precipitation_mm"] is not None else None,
                "source": r["data_source"],
                "badge": "DEMO" if r["is_demo"] else "REAL",
            }
            for r in climate_rows
        ],
        "ndvi_history": [],
        "ndvi_latest": {
            "scene_id": ndvi_obs["scene_id"],
            "image_date": ndvi_obs["image_date"].isoformat(),
            "cloud_cover_pct": ndvi_obs["cloud_cover_pct"],
            "ndvi_mean": ndvi_obs["ndvi_mean"],
            "ndvi_min": ndvi_obs["ndvi_min"],
            "ndvi_max": ndvi_obs["ndvi_max"],
            "pixel_count": ndvi_obs["pixel_count"],
            "badge": "DEMO" if ndvi_obs["is_demo"] else "REAL",
        }
        if ndvi_obs
        else None,
        "nearby_infrastructure": [
            {
                "layer_type": r["layer_type"],
                "name": r["name"] or r["layer_type"],
                "distance_m": int(r["distance_m"] or 0),
                "badge": "DEMO" if r["is_mock"] else "REAL",
            }
            for r in nearby_infra
        ],
        "nearby_projects": [
            {
                "title": p["project_name"] or p["proposal_number"],
                "program_type": p["sector"] or "Environmental Clearance",
                "village": p["sub_district"] or row["tehsil"],
                "status": p["status"],
                "distance_m": None,
                "badge": "REAL",
            }
            for p in nearby_env_projects
        ]
        + [
            {
                "title": r["title"],
                "program_type": r["program_type"],
                "village": r["village"],
                "status": r["status"],
                "distance_m": int(r["distance_m"] or 0),
                "badge": "DEMO" if r["is_demo"] else "REAL",
            }
            for r in nearby_pilots
        ],
        "related_laws": [dict(d) for d in docs],
        "plain_language": {"en": summary_en, "hi": summary_hi},
        "official_links": {
            "mp_bhulekh": "https://webgis2.mpbhulekh.gov.in/",
            "ecourts": "https://services.ecourts.gov.in/ecourtindia_v6/",
            "igrmp": "https://www.mpigr.gov.in/",
            "rcms": "https://rcms.mp.gov.in/",
        },
        "evidence_trail": {
            "data_sources": [
                "MP Bhulekh WebGIS (via ramSeraph/indian_cadastrals)",
                "Bhuvan SISDP 2016-19 Land Cover",
                "Google Open Buildings 2023",
                "OpenStreetMap Overpass (nearby features)",
                "Open-Meteo ERA5 (if synced)",
                "PARIVESH MP Environmental Approvals (ODbL 1.0)",
            ],
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "disclaimer": "Research copy and decision-support report only — not a legal land record or diversion order. Verify officially on MP Bhulekh and eCourts.",
        },
    }


def render_khasra_report_pdf(report: dict[str, Any]) -> bytes:
    """Render a clean A4 PDF report for a real khasra parcel (zero owner PII)."""
    p = report["parcel"]
    d = report["disputes"]
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
    )
    styles = getSampleStyleSheet()
    story: list[Any] = []

    story.append(Paragraph(f"Indore Khasra Report — {p['village']} / Khasra {p['khasra_number']}", styles["Title"]))
    story.append(
        Paragraph(
            f"ULPIN: {p['ulpin']} | Tehsil: {p['tehsil']} | Village Code: {p['village_code']} | "
            f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 0.25 * cm))
    story.append(
        Paragraph(
            "<b>DATA PROVENANCE:</b> REAL cadastral research copy (not an official certified record). "
            "No owner names or personal identifiers are stored or exposed.",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 0.35 * cm))

    summary_rows = [
        ["Field", "Value"],
        ["Village / Tehsil", f"{p['village']}, Tehsil {p['tehsil']}, Indore (MP)"],
        ["Khasra Number", str(p["khasra_number"])],
        ["ULPIN", str(p["ulpin"])],
        ["Area", f"{p['area_hectares']:.4f} ha ({p['area_sqm']:,.0f} sq.m)"],
        ["Land Cover (2016-19)", f"{p['land_cover_label']} ({p['land_cover_2016_19']})"],
        ["Building Share (2023)", f"{p['building_share_2023'] * 100:.1f}% (Google Open Buildings 2023)"],
        [
            "Building Pressure Score",
            f"{p['pressure'] * 100:.1f} / 100 (NOT legal diversion status)"
            if p["pressure"] is not None
            else "N/A (not mapped as farmland in 2016-19)",
        ],
        [
            "Court Cases",
            d["mask_reason"]
            if d["cases_masked"]
            else f"{d['pending_count']} pending ({len(d['cases'])} total recorded)",
        ],
    ]
    tbl = Table(summary_rows, colWidths=[5.5 * cm, 11.5 * cm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 0.35 * cm))

    story.append(Paragraph("Plain-Language Summary", styles["Heading2"]))
    story.append(Paragraph(report["plain_language"]["en"], styles["Normal"]))
    story.append(Spacer(1, 0.3 * cm))

    infra = report.get("nearby_infrastructure") or []
    if infra:
        story.append(Paragraph("Nearby Infrastructure (OpenStreetMap REAL, within 1.5 km)", styles["Heading2"]))
        i_rows = [["Type", "Name", "Distance (m)"]] + [
            [str(x["layer_type"]), str(x["name"])[:65], str(x["distance_m"])] for x in infra
        ]
        itbl = Table(i_rows, colWidths=[3.5 * cm, 10.5 * cm, 3 * cm])
        itbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(itbl)
        story.append(Spacer(1, 0.3 * cm))

    story.append(Paragraph("Sources & Verification Notice", styles["Heading2"]))
    story.append(Paragraph(SOURCE_ATTRIBUTION, styles["Normal"]))
    story.append(Spacer(1, 0.15 * cm))
    story.append(
        Paragraph(
            "NOT A CERTIFIED COPY — Academic prototype display only. Obtain official certified "
            "Khasra / B-1 copies from MP Bhulekh (webgis2.mpbhulekh.gov.in), IGRMP (www.mpigr.gov.in), "
            "eCourts India (services.ecourts.gov.in/ecourtindia_v6/), or MP RCCMS (rcms.mp.gov.in).",
            styles["Italic"],
        )
    )
    doc.build(story)
    return buf.getvalue()
