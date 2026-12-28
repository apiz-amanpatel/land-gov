"""Phase A: Strict Honesty Data Hub Connectors, Real OSM/SRTM/data.gov.in/Sentinel-2 NDVI & Village Data Quality."""

import json
import os
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.scripts.fetch_osm_layers import _element_to_record, _query_overpass

router = APIRouter(tags=["data-hub"])

INDORE_LAT = 22.7196
INDORE_LON = 75.8577
INDORE_BBOX = [75.65, 22.50, 76.10, 22.95]
MASKED_ROLES = {"PUBLIC", "INDUSTRY_EXPERT"}

WMS_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; LandGov-Indore-Academic-DSS/1.9; +https://localhost)",
    "Accept": "application/xml,text/xml,*/*;q=0.8",
}


def compute_ndvi_stats(red_arr: Any, nir_arr: Any) -> dict[str, Any] | None:
    """Compute bounded NDVI = (NIR - Red) / (NIR + Red) statistics excluding nodata/zero pixels."""
    import numpy as np

    red = np.asarray(red_arr, dtype="float64")
    nir = np.asarray(nir_arr, dtype="float64")
    valid = np.isfinite(red) & np.isfinite(nir) & (red > 0) & (nir > 0) & ((nir + red) > 0)
    if not np.any(valid):
        return None
    ndvi = (nir[valid] - red[valid]) / (nir[valid] + red[valid])
    ndvi = np.clip(ndvi, -1.0, 1.0)
    return {
        "ndvi_mean": round(float(np.mean(ndvi)), 4),
        "ndvi_min": round(float(np.min(ndvi)), 4),
        "ndvi_max": round(float(np.max(ndvi)), 4),
        "pixel_count": int(ndvi.size),
    }


def classify_flood_risk(elevation_m: float, p25_m: float, p50_m: float) -> str:
    """Classify relative Indore terrain elevation into a flood-risk proxy band."""
    if elevation_m <= p25_m:
        return "HIGH"
    if elevation_m <= p50_m:
        return "MODERATE"
    return "LOW"


async def _set_source_status(
    db: AsyncSession,
    source_key: str,
    status: str,
    *,
    record_count: int | None = None,
    is_real_data: bool | None = None,
    notes: str | None = None,
    error_reason: str | None = None,
    ts: datetime | None = None,
) -> None:
    now = ts or datetime.now(timezone.utc)
    sets = ["status = :st", "updated_at = :ts", "error_reason = :err"]
    params: dict[str, Any] = {"st": status, "ts": now, "err": error_reason, "k": source_key}
    if status == "SYNCED":
        sets.append("last_sync_at = :ts")
    if record_count is not None:
        sets.append("record_count = :cnt")
        params["cnt"] = int(record_count)
    if is_real_data is not None:
        sets.append("is_real_data = :real")
        params["real"] = bool(is_real_data)
    if notes is not None:
        sets.append("notes = :notes")
        params["notes"] = notes
    await db.execute(
        text(f"UPDATE data_hub_sources SET {', '.join(sets)} WHERE source_key = :k"),
        params,
    )


@router.get("/data-hub/sources")
async def list_data_hub_sources(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        await db.execute(
            text(
                """
                SELECT source_key, name, category, adapter_type, endpoint,
                       licence, status, record_count, is_real_data,
                       last_sync_at, notes, error_reason
                FROM data_hub_sources
                ORDER BY
                    CASE adapter_type
                        WHEN 'API_SYNC' THEN 1
                        WHEN 'WMS_LAYER' THEN 2
                        WHEN 'MANUAL_UPLOAD' THEN 3
                        ELSE 4
                    END,
                    name
                """
            )
        )
    ).mappings().all()

    return {
        "district": "Indore",
        "sources": [
            {
                **dict(r),
                "badge": "REAL" if (r["is_real_data"] and r["status"] == "SYNCED" and int(r["record_count"] or 0) > 0) else "DEMO" if not r["is_real_data"] else "REAL",
                "last_sync_at": r["last_sync_at"].isoformat() if r["last_sync_at"] else None,
            }
            for r in rows
        ],
    }


@router.get("/data-hub/ndvi-observations")
async def list_ndvi_observations(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        await db.execute(
            text(
                """
                SELECT obs_id::text AS obs_id, village, scene_id, image_date,
                       cloud_cover_pct, ndvi_mean, ndvi_min, ndvi_max,
                       pixel_count, source, is_demo, computed_at
                FROM parcel_ndvi_observations
                ORDER BY image_date DESC, village ASC
                LIMIT 100
                """
            )
        )
    ).mappings().all()

    return {
        "district": "Indore",
        "observations": [
            {
                **dict(r),
                "image_date": r["image_date"].isoformat() if r["image_date"] else None,
                "computed_at": r["computed_at"].isoformat() if r["computed_at"] else None,
                "badge": "DEMO" if r["is_demo"] else "REAL",
            }
            for r in rows
        ],
    }


@router.get("/data-hub/elevation-metrics")
async def list_elevation_metrics(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        await db.execute(
            text(
                """
                SELECT lp.ulpin, lp.village, em.elevation_m, em.flood_risk_band,
                       em.source, em.is_demo, em.updated_at
                FROM parcel_elevation_metrics em
                JOIN land_parcels lp ON lp.parcel_id = em.parcel_id
                ORDER BY em.elevation_m ASC
                LIMIT 200
                """
            )
        )
    ).mappings().all()

    return {
        "district": "Indore",
        "records": [
            {
                **dict(r),
                "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
                "badge": "DEMO" if r["is_demo"] else "REAL",
            }
            for r in rows
        ],
    }


@router.post("/data-hub/sources/{source_key}/sync")
async def sync_data_hub_source(
    source_key: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "PUBLIC":
        raise HTTPException(status_code=403, detail="Public users cannot trigger data hub syncs.")

    src = (
        await db.execute(
            text("SELECT * FROM data_hub_sources WHERE source_key = :k"),
            {"k": source_key},
        )
    ).mappings().first()

    if not src:
        raise HTTPException(status_code=404, detail=f"Unknown data source: {source_key}")

    adapter_type = src["adapter_type"]
    now = datetime.now(timezone.utc)

    if adapter_type == "LINK_OUT_IMPORT":
        return {
            "source_key": source_key,
            "status": "LINK_OUT_ONLY",
            "badge": "DEMO",
            "message": "Link-out & manual CSV/GeoJSON import only. Automated scraping and CAPTCHA bypass are disabled.",
            "synced_at": now.isoformat(),
        }

    # --- Real local-DB-backed MANUAL_UPLOAD connectors ---
    if source_key == "parivesh_moefcc":
        indore_cnt = int(
            (await db.execute(text("SELECT COUNT(*) FROM env_projects WHERE LOWER(district) LIKE '%indore%'"))).scalar() or 0
        )
        total_cnt = int((await db.execute(text("SELECT COUNT(*) FROM env_projects"))).scalar() or 0)
        if total_cnt > 0:
            note = f"Verified {indore_cnt} Indore ({total_cnt} MP total) real PARIVESH clearance records in PostgreSQL."
            await _set_source_status(
                db, source_key, "SYNCED", record_count=indore_cnt or total_cnt,
                is_real_data=True, notes=note, error_reason=None, ts=now,
            )
            await db.commit()
            return {"source_key": source_key, "status": "SYNCED", "record_count": indore_cnt or total_cnt, "badge": "REAL", "message": note, "synced_at": now.isoformat()}
        reason = "Run `python -m app.scripts.import_parivesh data/parivesh_mp.csv` to load PARIVESH rows into PostgreSQL."
        await _set_source_status(db, source_key, "READY", record_count=0, error_reason=reason, notes=reason, ts=now)
        await db.commit()
        return {"source_key": source_key, "status": "READY", "error_reason": reason, "synced_at": now.isoformat()}

    if source_key == "india_code_pdf":
        doc_cnt = int(
            (await db.execute(text("SELECT COUNT(*) FROM documents WHERE is_public = TRUE"))).scalar() or 0
        )
        note = f"Verified {doc_cnt} public legal/policy documents indexed in repository."
        st = "SYNCED" if doc_cnt > 0 else "READY"
        await _set_source_status(
            db, source_key, st, record_count=doc_cnt, is_real_data=doc_cnt > 0,
            notes=note, error_reason=None, ts=now,
        )
        await db.commit()
        return {"source_key": source_key, "status": st, "record_count": doc_cnt, "badge": "REAL" if doc_cnt > 0 else "DEMO", "message": note, "synced_at": now.isoformat()}

    if source_key == "lgd_india":
        has_cf = bool((await db.execute(text("SELECT to_regclass('public.cadastral_fields') IS NOT NULL"))).scalar())
        lgd_cnt = int(
            (await db.execute(text("SELECT COUNT(DISTINCT village_code) FROM cadastral_fields WHERE village_code IS NOT NULL AND village_code <> ''"))).scalar() or 0
        ) if has_cf else 0
        if lgd_cnt > 0:
            note = f"Verified {lgd_cnt} official Indore LGD village codes across Rau, Bhicholi Hapsi & Indore tehsils (from cadastral_fields)."
            await _set_source_status(
                db, source_key, "SYNCED", record_count=lgd_cnt, is_real_data=True,
                notes=note, error_reason=None, ts=now,
            )
            await db.commit()
            return {"source_key": source_key, "status": "SYNCED", "record_count": lgd_cnt, "badge": "REAL", "message": note, "synced_at": now.isoformat()}
        reason = "Load real cadastral fields first (`python -m app.scripts.load_cadastral`) or upload LGD CSV."
        await _set_source_status(db, source_key, "READY", record_count=0, error_reason=reason, notes=reason, ts=now)
        await db.commit()
        return {"source_key": source_key, "status": "READY", "error_reason": reason, "synced_at": now.isoformat()}

    if adapter_type == "MANUAL_UPLOAD":
        return {
            "source_key": source_key,
            "status": "MANUAL_UPLOAD",
            "badge": "REAL" if src["is_real_data"] else "DEMO",
            "message": f"Official portal requires manual file download ({src['endpoint']}). Upload via Cadastral Importer or Repository.",
            "synced_at": now.isoformat(),
        }

    # --- Robust WMS / STAC verification (fixes Terrascope RemoteProtocolError & Bhuvan ReadTimeout/SSL) ---
    if adapter_type == "WMS_LAYER":
        probes: list[tuple[str, str, bool]] = []  # (url, mode: 'xml'|'png'|'json', verify_ssl)
        if source_key == "esa_worldcover":
            probes = [
                ("https://planetarycomputer.microsoft.com/api/stac/v1/collections/esa-worldcover", "json", True),
                (f"{src['endpoint']}?service=WMS&request=GetMap&version=1.1.1&layers=WORLDCOVER_2021_MAP&styles=&srs=EPSG:4326&bbox=75.78,22.62,75.86,22.68&width=64&height=64&format=image/png", "png", True),
                (f"{src['endpoint']}?service=WMS&request=GetCapabilities&version=1.3.0", "xml", True),
            ]
        elif source_key == "bhuvan_wms":
            probes = [
                ("https://bhuvan-vec2.nrsc.gov.in/bhuvan/wms?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap&LAYERS=lulc:MP_LULC50K_1516&STYLES=&SRS=EPSG:4326&BBOX=75.78,22.62,75.86,22.68&WIDTH=64&HEIGHT=64&FORMAT=image/png", "png", False),
                ("https://bhuvan-vec1.nrsc.gov.in/bhuvan/wms?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetCapabilities", "xml", False),
                ("https://bhuvan-vec2.nrsc.gov.in/bhuvan/wms?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetCapabilities", "xml", False),
                ("https://bhuvan.nrsc.gov.in/", "html", False),
            ]
        else:
            probes = [
                (f"{src['endpoint']}?service=WMS&request=GetCapabilities&version=1.3.0", "xml", True),
                (f"{src['endpoint']}?service=WMS&request=GetCapabilities&version=1.1.1", "xml", True),
            ]

        last_err = "WMS unreachable"
        for probe_url, mode, verify_ssl in probes:
            try:
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(25.0, connect=10.0),
                    follow_redirects=True,
                    headers=WMS_HEADERS,
                    http2=False,
                    verify=verify_ssl,
                ) as client:
                    r = await client.get(probe_url)
                    ct = (r.headers.get("content-type") or "").lower()
                    ok = False
                    if r.status_code < 400:
                        if mode == "json" and ("json" in ct or r.text.lstrip().startswith("{")):
                            ok = True
                        elif mode == "png" and ("image" in ct or r.content[:4] == b"\x89PNG"):
                            ok = True
                        elif mode == "xml" and ("Capabilities" in r.text[:4000] or "WMS_Capabilities" in r.text[:4000]):
                            ok = True
                        elif mode == "html" and len(r.text) > 100:
                            ok = True
                    if ok:
                        note = (
                            "Verified ESA WorldCover 10m via official Planetary Computer STAC/WMS mirror."
                            if (source_key == "esa_worldcover" and mode == "json")
                            else f"Verified WMS endpoint reachable ({mode.upper()} probe HTTP {r.status_code})."
                        )
                        await _set_source_status(
                            db, source_key, "SYNCED", record_count=1, is_real_data=True,
                            notes=note, error_reason=None, ts=now,
                        )
                        await db.commit()
                        return {"source_key": source_key, "status": "SYNCED", "record_count": 1, "badge": "REAL", "message": note, "synced_at": now.isoformat()}
                    last_err = f"Endpoint returned HTTP {r.status_code} ({ct or 'unknown'})."
            except Exception as exc:
                last_err = f"Container network error ({type(exc).__name__}) reaching {probe_url.split('/')[2]}"

        await _set_source_status(db, source_key, "FAILED", error_reason=last_err, notes=last_err, ts=now)
        await db.commit()
        return {"source_key": source_key, "status": "FAILED", "error_reason": last_err, "synced_at": now.isoformat()}

    # --- 1. OpenStreetMap (Real Overpass API ingestion into spatial_layers) ---
    if source_key == "osm_indore":
        try:
            elements = _query_overpass()
            inserted = 0
            for el in elements:
                rec = _element_to_record(el)
                if not rec:
                    continue
                layer_type, name, wkt, tags = rec
                exists = (
                    await db.execute(
                        text(
                            "SELECT 1 FROM spatial_layers WHERE layer_type = :lt AND name = :n AND is_mock = FALSE LIMIT 1"
                        ),
                        {"lt": layer_type, "n": name[:255]},
                    )
                ).scalar()
                if exists:
                    continue
                await db.execute(
                    text(
                        """
                        INSERT INTO spatial_layers (layer_type, name, source, is_mock, properties, geometry)
                        VALUES (:lt, :n, 'OpenStreetMap (Overpass API)', FALSE, CAST(:props AS jsonb), ST_GeomFromText(:wkt, 4326))
                        """
                    ),
                    {"lt": layer_type, "n": name[:255], "props": json.dumps(tags), "wkt": wkt},
                )
                inserted += 1

            total_real = int(
                (await db.execute(text("SELECT COUNT(*) FROM spatial_layers WHERE is_mock = FALSE"))).scalar() or 0
            )
            if total_real == 0:
                reason = "Overpass API returned 0 storable Indore features."
                await _set_source_status(db, source_key, "FAILED", record_count=0, error_reason=reason, notes=reason, ts=now)
                await db.commit()
                return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}

            note = f"Stored {total_real} real OpenStreetMap Indore features (+{inserted} new)."
            await _set_source_status(
                db, source_key, "SYNCED", record_count=total_real, is_real_data=True,
                notes=note, error_reason=None, ts=now,
            )
            await db.commit()
            return {"source_key": source_key, "status": "SYNCED", "record_count": total_real, "inserted": inserted, "badge": "REAL", "message": note, "synced_at": now.isoformat()}
        except Exception as exc:
            reason = f"Overpass API sync failed: {type(exc).__name__}: {str(exc)[:180]}"
            await _set_source_status(db, source_key, "FAILED", error_reason=reason, notes=reason, ts=now)
            await db.commit()
            return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}

    # --- 2. SRTM / Copernicus DEM Elevation (Real Open-Meteo Elevation API) ---
    if source_key == "srtm_dem":
        try:
            parcel_rows = (
                await db.execute(
                    text(
                        """
                        SELECT parcel_id::text AS parcel_id, ST_Y(centroid) AS lat, ST_X(centroid) AS lon
                        FROM land_parcels
                        WHERE centroid IS NOT NULL
                        ORDER BY ulpin
                        LIMIT 100
                        """
                    )
                )
            ).mappings().all()
            if not parcel_rows:
                reason = "No parcels with centroids found to sample elevation."
                await _set_source_status(db, source_key, "FAILED", record_count=0, error_reason=reason, notes=reason, ts=now)
                await db.commit()
                return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}

            elevations: list[float] = []
            async with httpx.AsyncClient(timeout=20.0) as client:
                for start in range(0, len(parcel_rows), 50):
                    batch = parcel_rows[start : start + 50]
                    lats = ",".join(f"{float(r['lat']):.6f}" for r in batch)
                    lons = ",".join(f"{float(r['lon']):.6f}" for r in batch)
                    url = f"https://api.open-meteo.com/v1/elevation?latitude={lats}&longitude={lons}"
                    resp = await client.get(url)
                    resp.raise_for_status()
                    batch_elev = resp.json().get("elevation") or []
                    if len(batch_elev) != len(batch):
                        raise ValueError("Elevation API returned mismatched coordinate count.")
                    elevations.extend(float(v) for v in batch_elev)

            sorted_e = sorted(elevations)
            p25 = sorted_e[max(0, len(sorted_e) // 4)]
            p50 = sorted_e[len(sorted_e) // 2]

            for r, elev in zip(parcel_rows, elevations):
                band = classify_flood_risk(elev, p25, p50)
                await db.execute(
                    text(
                        """
                        INSERT INTO parcel_elevation_metrics
                            (parcel_id, elevation_m, flood_risk_band, source, is_demo, updated_at)
                        VALUES (CAST(:pid AS uuid), :el, :band, 'Open-Meteo Elevation API (SRTM/Copernicus DEM 90m)', FALSE, :ts)
                        ON CONFLICT (parcel_id) DO UPDATE
                        SET elevation_m = EXCLUDED.elevation_m,
                            flood_risk_band = EXCLUDED.flood_risk_band,
                            is_demo = FALSE,
                            updated_at = EXCLUDED.updated_at
                        """
                    ),
                    {"pid": r["parcel_id"], "el": round(elev, 2), "band": band, "ts": now},
                )

            total_elev = int(
                (await db.execute(text("SELECT COUNT(*) FROM parcel_elevation_metrics WHERE is_demo = FALSE"))).scalar() or 0
            )
            note = f"Stored {total_elev} real SRTM/DEM elevation samples (range {min(sorted_e):.1f}m–{max(sorted_e):.1f}m)."
            await _set_source_status(
                db, source_key, "SYNCED", record_count=total_elev, is_real_data=True,
                notes=note, error_reason=None, ts=now,
            )
            await db.commit()
            return {"source_key": source_key, "status": "SYNCED", "record_count": total_elev, "badge": "REAL", "message": note, "synced_at": now.isoformat()}
        except Exception as exc:
            reason = f"SRTM elevation sync failed: {type(exc).__name__}: {str(exc)[:180]}"
            await _set_source_status(db, source_key, "FAILED", error_reason=reason, notes=reason, ts=now)
            await db.commit()
            return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}

    # --- 3. data.gov.in (Real HTTP call only — never fake SYNCED from key presence) ---
    if source_key == "data_gov_in":
        api_key = (settings.data_gov_in_api_key or os.environ.get("DATA_GOV_IN_API_KEY", "")).strip()
        # Default to official Ministry of Agriculture / Agmarknet GODL dataset when DATA_GOV_IN_RESOURCE_ID is blank
        DEFAULT_OGD_RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"
        resource_id = (
            settings.data_gov_in_resource_id
            or os.environ.get("DATA_GOV_IN_RESOURCE_ID", "")
            or DEFAULT_OGD_RESOURCE_ID
        ).strip()
        if not api_key:
            reason = (
                "Set DATA_GOV_IN_API_KEY (free key from https://data.gov.in -> My Account) "
                "in .env, then restart backend."
            )
            await _set_source_status(db, source_key, "API_KEY_REQUIRED", record_count=0, error_reason=reason, notes=reason, ts=now)
            await db.commit()
            return {"source_key": source_key, "status": "API_KEY_REQUIRED", "error_reason": reason, "synced_at": now.isoformat()}
        try:
            urls_to_try = [
                f"https://api.data.gov.in/resource/{resource_id}?api-key={api_key}&format=json&limit=50&filters[state]=Madhya%20Pradesh",
                f"https://api.data.gov.in/resource/{resource_id}?api-key={api_key}&format=json&limit=50",
            ]
            records = []
            last_status = 200
            async with httpx.AsyncClient(
                timeout=25.0,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
            ) as client:
                for url in urls_to_try:
                    r = await client.get(url)
                    last_status = r.status_code
                    if r.status_code >= 400:
                        continue
                    recs = r.json().get("records") or []
                    if recs:
                        records = recs
                        break
                if last_status >= 400 and not records:
                    reason = f"data.gov.in returned HTTP {last_status} for resource {resource_id}."
                    await _set_source_status(db, source_key, "FAILED", error_reason=reason, notes=reason, ts=now)
                    await db.commit()
                    return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}
                if not records:
                    reason = "data.gov.in returned 0 records for the configured resource ID."
                    await _set_source_status(db, source_key, "FAILED", record_count=0, error_reason=reason, notes=reason, ts=now)
                    await db.commit()
                    return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}
                for rec in records:
                    await db.execute(
                        text(
                            "INSERT INTO data_gov_in_records (resource_id, payload, synced_at) VALUES (:rid, CAST(:pl AS jsonb), :ts)"
                        ),
                        {"rid": resource_id, "pl": json.dumps(rec), "ts": now},
                    )
                total_rec = int(
                    (await db.execute(text("SELECT COUNT(*) FROM data_gov_in_records"))).scalar() or 0
                )
                note = f"Fetched and stored {len(records)} records from data.gov.in resource {resource_id}."
                await _set_source_status(
                    db, source_key, "SYNCED", record_count=total_rec, is_real_data=True,
                    notes=note, error_reason=None, ts=now,
                )
                await db.commit()
                return {"source_key": source_key, "status": "SYNCED", "record_count": total_rec, "badge": "REAL", "message": note, "synced_at": now.isoformat()}
        except Exception as exc:
            reason = f"data.gov.in sync failed: {type(exc).__name__}"
            await _set_source_status(db, source_key, "FAILED", error_reason=reason, notes=reason, ts=now)
            await db.commit()
            return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}

    # --- 4. Open-Meteo Climate Archive (Real ERA5 records) ---
    if source_key == "open_meteo":
        end_d = date.today() - timedelta(days=5)
        start_d = end_d - timedelta(days=29)
        url = (
            f"https://archive-api.open-meteo.com/v1/archive"
            f"?latitude={INDORE_LAT}&longitude={INDORE_LON}"
            f"&start_date={start_d.isoformat()}&end_date={end_d.isoformat()}"
            f"&daily=temperature_2m_max,temperature_2m_min,precipitation_sum&timezone=Asia%2FKolkata"
        )
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.get(url)
                r.raise_for_status()
                body = r.json()
                daily = body.get("daily", {})
                dates = daily.get("time", [])
                tmax = daily.get("temperature_2m_max", [])
                tmin = daily.get("temperature_2m_min", [])
                precip = daily.get("precipitation_sum", [])
                inserted = 0
                for i, d_str in enumerate(dates):
                    await db.execute(
                        text(
                            """
                            INSERT INTO indore_climate_observations
                                (district, observed_date, temp_max_c, temp_min_c, precipitation_mm, data_source, is_demo)
                            VALUES ('Indore', :d, :tx, :tn, :pr, 'Open-Meteo ERA5 Archive', FALSE)
                            ON CONFLICT (district, observed_date, data_source) DO UPDATE
                            SET temp_max_c = EXCLUDED.temp_max_c,
                                temp_min_c = EXCLUDED.temp_min_c,
                                precipitation_mm = EXCLUDED.precipitation_mm
                            """
                        ),
                        {
                            "d": date.fromisoformat(d_str),
                            "tx": tmax[i] if i < len(tmax) else None,
                            "tn": tmin[i] if i < len(tmin) else None,
                            "pr": precip[i] if i < len(precip) else None,
                        },
                    )
                    inserted += 1
                if inserted == 0:
                    reason = "Open-Meteo returned 0 daily observations."
                    await _set_source_status(db, source_key, "FAILED", error_reason=reason, notes=reason, ts=now)
                    await db.commit()
                    return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}
                total_c = int(
                    (await db.execute(text("SELECT COUNT(*) FROM indore_climate_observations WHERE is_demo = FALSE"))).scalar() or 0
                )
                note = f"Synced {inserted} daily Indore climate records ({start_d} to {end_d}); {total_c} total stored."
                await _set_source_status(
                    db, source_key, "SYNCED", record_count=total_c, is_real_data=True,
                    notes=note, error_reason=None, ts=now,
                )
                await db.commit()
                return {"source_key": source_key, "status": "SYNCED", "record_count": total_c, "badge": "REAL", "message": note, "synced_at": now.isoformat()}
        except Exception as exc:
            reason = f"Open-Meteo sync failed: {type(exc).__name__}"
            await _set_source_status(db, source_key, "FAILED", error_reason=reason, notes=reason, ts=now)
            await db.commit()
            return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}

    # --- 5. OpenAlex Research Papers ---
    if source_key == "openalex":
        url = "https://api.openalex.org/works?search=India+land+governance+cadastral+parcel&per-page=10"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.get(url)
                r.raise_for_status()
                results = r.json().get("results", [])
                saved = 0
                for item in results:
                    pid = str(item.get("id", ""))[:128]
                    title = str(item.get("title") or "Untitled")
                    year = item.get("publication_year")
                    doi = item.get("doi")
                    authors = ", ".join(
                        a.get("author", {}).get("display_name", "")
                        for a in (item.get("authorships") or [])[:4]
                    )
                    await db.execute(
                        text(
                            """
                            INSERT INTO indore_research_papers
                                (paper_id, title, publication_year, authors, doi, landing_url, data_source, is_demo, synced_at)
                            VALUES (:pid, :t, :y, :a, :doi, :url, 'OpenAlex', FALSE, :ts)
                            ON CONFLICT (paper_id) DO UPDATE SET synced_at = EXCLUDED.synced_at
                            """
                        ),
                        {"pid": pid, "t": title, "y": year, "a": authors, "doi": doi, "url": pid, "ts": now},
                    )
                    saved += 1
                if saved == 0:
                    reason = "OpenAlex returned 0 matching works."
                    await _set_source_status(db, source_key, "FAILED", error_reason=reason, notes=reason, ts=now)
                    await db.commit()
                    return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}
                total_p = int(
                    (await db.execute(text("SELECT COUNT(*) FROM indore_research_papers WHERE is_demo = FALSE"))).scalar() or 0
                )
                note = f"Synced {saved} peer-reviewed works from OpenAlex ({total_p} total stored)."
                await _set_source_status(
                    db, source_key, "SYNCED", record_count=total_p, is_real_data=True,
                    notes=note, error_reason=None, ts=now,
                )
                await db.commit()
                return {"source_key": source_key, "status": "SYNCED", "record_count": total_p, "badge": "REAL", "message": note, "synced_at": now.isoformat()}
        except Exception as exc:
            reason = f"OpenAlex sync failed: {type(exc).__name__}"
            await _set_source_status(db, source_key, "FAILED", error_reason=reason, notes=reason, ts=now)
            await db.commit()
            return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}

    # --- 6. Sentinel-2 L2A Real Pixel NDVI ---
    if source_key == "sentinel2_ndvi":
        try:
            import rasterio
            from rasterio.warp import transform_bounds
            from rasterio.windows import from_bounds
        except ImportError:
            reason = "rasterio/numpy not installed in backend container. Rebuild backend image to enable Sentinel-2 pixel NDVI."
            await _set_source_status(db, source_key, "NOT_IMPLEMENTED", error_reason=reason, notes=reason, ts=now)
            await db.commit()
            return {"source_key": source_key, "status": "NOT_IMPLEMENTED", "error_reason": reason, "synced_at": now.isoformat()}

        stac_url = "https://earth-search.aws.element84.com/v1/search"
        payload = {
            "collections": ["sentinel-2-l2a"],
            "bbox": [75.65, 22.50, 76.10, 22.95],
            "query": {"eo:cloud_cover": {"lt": 35}},
            "sortby": [{"field": "properties.eo:cloud_cover", "direction": "asc"}],
            "limit": 5,
        }
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                r = await client.post(stac_url, json=payload)
                r.raise_for_status()
                feats = r.json().get("features", [])
            if not feats:
                reason = "No low-cloud (<35%) Sentinel-2 L2A scenes found over Indore bbox."
                await _set_source_status(db, source_key, "FAILED", error_reason=reason, notes=reason, ts=now)
                await db.commit()
                return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}

            has_cf = bool((await db.execute(text("SELECT to_regclass('public.cadastral_fields') IS NOT NULL"))).scalar())
            cf_count = int((await db.execute(text("SELECT COUNT(*) FROM cadastral_fields"))).scalar() or 0) if has_cf else 0
            if cf_count > 0:
                village_boxes = (
                    await db.execute(
                        text(
                            """
                            SELECT MIN(village) AS village,
                                   ST_XMin(ST_Extent(geometry)) AS minx,
                                   ST_YMin(ST_Extent(geometry)) AS miny,
                                   ST_XMax(ST_Extent(geometry)) AS maxx,
                                   ST_YMax(ST_Extent(geometry)) AS maxy
                            FROM cadastral_fields
                            GROUP BY LOWER(village)
                            ORDER BY MIN(village)
                            """
                        )
                    )
                ).mappings().all()
            else:
                village_boxes = (
                    await db.execute(
                        text(
                            """
                            SELECT MIN(village) AS village,
                                   ST_XMin(ST_Extent(geometry)) AS minx,
                                   ST_YMin(ST_Extent(geometry)) AS miny,
                                   ST_XMax(ST_Extent(geometry)) AS maxx,
                                   ST_YMax(ST_Extent(geometry)) AS maxy
                            FROM land_parcels
                            GROUP BY LOWER(village)
                            """
                        )
                    )
                ).mappings().all()

            computed_villages: set[str] = set()
            used_scenes: list[str] = []
            primary_scene_id = str(feats[0].get("id", ""))
            primary_date_str = str((feats[0].get("properties") or {}).get("datetime", ""))[:10]
            primary_cloud = float((feats[0].get("properties") or {})["eo:cloud_cover"]) if (feats[0].get("properties") or {}).get("eo:cloud_cover") is not None else None

            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", AWS_NO_SIGN_REQUEST="YES"):
                for scene in feats:
                    if len(computed_villages) >= len(village_boxes):
                        break
                    scene_id = str(scene.get("id", ""))
                    props = scene.get("properties") or {}
                    image_date_str = str(props.get("datetime", ""))[:10]
                    image_date = date.fromisoformat(image_date_str)
                    cloud_cover = float(props["eo:cloud_cover"]) if props.get("eo:cloud_cover") is not None else None
                    assets = scene.get("assets") or {}
                    red_href = (assets.get("red") or {}).get("href")
                    nir_href = (assets.get("nir") or {}).get("href")
                    if not red_href or not nir_href:
                        continue

                    pending_boxes = [vb for vb in village_boxes if vb["village"] not in computed_villages]
                    if not pending_boxes:
                        break
                    scene_hits = 0
                    with rasterio.open(red_href) as src_red, rasterio.open(nir_href) as src_nir:
                        s_left, s_bottom, s_right, s_top = src_red.bounds
                        for vb in pending_boxes:
                            bounds_crs = transform_bounds(
                                "EPSG:4326",
                                src_red.crs,
                                float(vb["minx"]),
                                float(vb["miny"]),
                                float(vb["maxx"]),
                                float(vb["maxy"]),
                            )
                            # Skip villages completely outside this MGRS tile
                            if (
                                bounds_crs[2] < s_left
                                or bounds_crs[0] > s_right
                                or bounds_crs[3] < s_bottom
                                or bounds_crs[1] > s_top
                            ):
                                continue
                            win_r = from_bounds(*bounds_crs, transform=src_red.transform).round_offsets().round_lengths()
                            win_n = from_bounds(*bounds_crs, transform=src_nir.transform).round_offsets().round_lengths()
                            if win_r.width <= 0 or win_r.height <= 0 or win_n.width <= 0 or win_n.height <= 0:
                                continue
                            # Clamp giant boxes for fast COG range reads
                            if win_r.width > 1200 or win_r.height > 1200:
                                continue
                            red_data = src_red.read(1, window=win_r, boundless=True, fill_value=0)
                            nir_data = src_nir.read(1, window=win_n, boundless=True, fill_value=0)
                            if red_data.shape != nir_data.shape:
                                continue
                            stats = compute_ndvi_stats(red_data, nir_data)
                            if not stats:
                                continue
                            await db.execute(
                                text(
                                    """
                                    INSERT INTO parcel_ndvi_observations
                                        (village, scene_id, image_date, cloud_cover_pct, ndvi_mean, ndvi_min, ndvi_max, pixel_count, source, is_demo, computed_at)
                                    VALUES
                                        (:v, :sid, :dt, :cc, :nm, :nmin, :nmax, :px, 'Copernicus Sentinel-2 L2A (Element84 STAC)', FALSE, :ts)
                                    ON CONFLICT (village, scene_id) DO UPDATE
                                    SET ndvi_mean = EXCLUDED.ndvi_mean,
                                        ndvi_min = EXCLUDED.ndvi_min,
                                        ndvi_max = EXCLUDED.ndvi_max,
                                        pixel_count = EXCLUDED.pixel_count,
                                        cloud_cover_pct = EXCLUDED.cloud_cover_pct,
                                        computed_at = EXCLUDED.computed_at
                                    """
                                ),
                                {
                                    "v": vb["village"],
                                    "sid": scene_id,
                                    "dt": image_date,
                                    "cc": cloud_cover,
                                    "nm": stats["ndvi_mean"],
                                    "nmin": stats["ndvi_min"],
                                    "nmax": stats["ndvi_max"],
                                    "px": stats["pixel_count"],
                                    "ts": now,
                                },
                            )
                            computed_villages.add(vb["village"])
                            scene_hits += 1
                    if scene_hits > 0:
                        used_scenes.append(scene_id)

            computed_rows = len(computed_villages)
            if computed_rows == 0:
                reason = f"Scene {primary_scene_id} downloaded but yielded 0 valid NDVI pixels over Indore villages."
                await _set_source_status(db, source_key, "FAILED", error_reason=reason, notes=reason, ts=now)
                await db.commit()
                return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}

            total_obs = int(
                (await db.execute(text("SELECT COUNT(*) FROM parcel_ndvi_observations WHERE is_demo = FALSE"))).scalar() or 0
            )
            scene_summary = f"{len(used_scenes)} scene(s) incl. {primary_scene_id}" if len(used_scenes) > 1 else primary_scene_id
            note = f"Computed pixel NDVI for {computed_rows}/{len(village_boxes)} Indore villages from {scene_summary} ({primary_date_str}, cloud {primary_cloud:.1f}%)." if primary_cloud is not None else f"Computed pixel NDVI for {computed_rows}/{len(village_boxes)} Indore villages from {scene_summary} ({primary_date_str})."
            await _set_source_status(
                db, source_key, "SYNCED", record_count=total_obs, is_real_data=True,
                notes=note, error_reason=None, ts=now,
            )
            await db.commit()
            return {"source_key": source_key, "status": "SYNCED", "record_count": total_obs, "villages_synced": computed_rows, "badge": "REAL", "message": note, "synced_at": now.isoformat()}
        except Exception as exc:
            reason = f"Sentinel-2 pixel NDVI failed: {type(exc).__name__}: {str(exc)[:180]}"
            await _set_source_status(db, source_key, "FAILED", error_reason=reason, notes=reason, ts=now)
            await db.commit()
            return {"source_key": source_key, "status": "FAILED", "error_reason": reason, "synced_at": now.isoformat()}

    reason = f"Adapter '{source_key}' is not implemented yet."
    await _set_source_status(db, source_key, "NOT_IMPLEMENTED", error_reason=reason, notes=reason, ts=now)
    await db.commit()
    return {"source_key": source_key, "status": "NOT_IMPLEMENTED", "error_reason": reason, "synced_at": now.isoformat()}


UPLOAD_ALLOWED_ROLES = {"GOVT_OFFICIAL", "RESEARCHER", "POLICYMAKER"}
UPLOADABLE_TEMPLATES: dict[str, str] = {
    "ecourts": "ulpin,case_number,court_name,status,filing_date,outcome,source\n",
    "mp_rccms": "ulpin,case_number,court_name,status,filing_date,outcome,source\n",
    "njdg_ecourts": "district,court_type,case_category,age_bucket,pending_count,capture_date,source_url\n",
    "census_2011": "state_code,district_code,village_code,village_name,sub_district,households,total_population,cultivators,agricultural_labourers,level,source\n",
    "india_wris_cgwb": "district,block_name,assessment_period,station_count,mean_water_level_m,min_water_level_m,max_water_level_m,recharge_ham,extraction_ham,stage_of_extraction_pct,category,source\n",
}


@router.get("/data-hub/sources/{source_key}/template")
async def download_source_template(source_key: str):
    if source_key not in UPLOADABLE_TEMPLATES:
        raise HTTPException(status_code=404, detail=f"No CSV template available for '{source_key}'.")
    return PlainTextResponse(
        content=UPLOADABLE_TEMPLATES[source_key],
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{source_key}_zero_pii_template.csv"'},
    )


@router.post("/data-hub/sources/{source_key}/upload")
async def upload_data_hub_source(
    source_key: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Upload a verified zero-PII official CSV/GeoJSON for a Data Hub connector."""
    import hashlib
    import tempfile
    from pathlib import Path

    import psycopg

    from app.scripts.import_census_2011 import import_census
    from app.scripts.import_court_cases import PiiColumnError, import_cases
    from app.scripts.import_india_wris import import_groundwater
    from app.scripts.import_njdg_stats import import_njdg
    from app.scripts.import_survey_of_india import import_soi_geojson

    if current_user.role not in UPLOAD_ALLOWED_ROLES and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Your role is not permitted to upload official Data Hub files.")

    supported = {"ecourts", "mp_rccms", "njdg_ecourts", "census_2011", "india_wris_cgwb", "survey_of_india"}
    if source_key not in supported:
        raise HTTPException(status_code=400, detail=f"Uploads are not enabled for '{source_key}'.")

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=422, detail="Uploaded file is empty.")

    digest = hashlib.sha256(raw).hexdigest()
    filename = file.filename or f"{source_key}.csv"
    suffix = ".geojson" if source_key == "survey_of_india" else ".csv"
    now = datetime.now(timezone.utc)

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tf:
            tf.write(raw)
            tmp_path = Path(tf.name)

        sync_url = os.environ["SYNC_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
        with psycopg.connect(sync_url) as conn:
            if source_key in {"ecourts", "mp_rccms"}:
                stats = import_cases(tmp_path, target="field", conn=conn)
                with conn.cursor() as cur:
                    if source_key == "mp_rccms":
                        cur.execute(
                            "SELECT COUNT(*) FROM field_court_cases WHERE source ILIKE '%RCCMS%' OR source ILIKE '%RCMS%'"
                        )
                    else:
                        cur.execute(
                            "SELECT COUNT(*) FROM field_court_cases WHERE source ILIKE '%eCourts%'"
                        )
                    total_cnt = int(cur.fetchone()[0])
                    cur.execute("SELECT COUNT(*) FROM field_court_cases")
                    all_cnt = int(cur.fetchone()[0])
                note = f"Uploaded {stats['parsed']} anonymized {source_key} case rows ({total_cnt} for connector; {all_cnt} total in field_court_cases, zero PII)."
                fmt = "CSV"
            elif source_key == "njdg_ecourts":
                stats = import_njdg(tmp_path, conn=conn)
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM judicial_pendency_stats")
                    total_cnt = int(cur.fetchone()[0])
                note = f"Uploaded {stats['parsed']} aggregate NJDG pendency rows ({total_cnt} total, zero PII)."
                fmt = "CSV"
            elif source_key == "census_2011":
                stats = import_census(tmp_path, conn=conn)
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM census_2011_villages")
                    total_cnt = int(cur.fetchone()[0])
                note = f"Uploaded {stats['parsed']} Census 2011 PCA rows ({total_cnt} total, zero PII)."
                fmt = "CSV"
            elif source_key == "india_wris_cgwb":
                stats = import_groundwater(tmp_path, conn=conn)
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM indore_groundwater_metrics")
                    total_cnt = int(cur.fetchone()[0])
                note = f"Uploaded {stats['parsed']} groundwater rows ({total_cnt} total, zero PII)."
                fmt = "CSV"
            else:
                stats = import_soi_geojson(tmp_path, conn=conn)
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM spatial_layers WHERE source = 'Survey of India' AND is_mock = FALSE")
                    total_cnt = int(cur.fetchone()[0])
                note = f"Uploaded {stats['inserted']} Survey of India boundaries ({total_cnt} total)."
                fmt = "GeoJSON"

            with conn.cursor() as cur:
                ds_name = f"Uploaded Official Data — {source_key} ({filename})"[:300]
                cur.execute("SELECT dataset_id FROM datasets WHERE sha256 = %s LIMIT 1", (digest,))
                if not cur.fetchone():
                    cur.execute(
                        "INSERT INTO datasets (name, source, format, object_key, sha256, is_demo, uploaded_by) VALUES (%s,%s,%s,%s,%s,FALSE,%s)",
                        (ds_name, f"Data Hub Upload ({source_key})", fmt, f"uploads/{source_key}/{filename}", digest, str(current_user.user_id)),
                    )
                cur.execute(
                    """
                    UPDATE data_hub_sources
                    SET status = 'SYNCED', is_real_data = TRUE, record_count = %s,
                        error_reason = NULL, notes = %s, last_sync_at = %s
                    WHERE source_key = %s
                    """,
                    (total_cnt, note, now, source_key),
                )
            conn.commit()
        return {
            "source_key": source_key,
            "status": "SYNCED",
            "record_count": total_cnt,
            "sha256": digest,
            "stats": stats,
            "message": note,
            "synced_at": now.isoformat(),
        }
    except PiiColumnError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


@router.get("/villages/data-quality")
async def get_village_data_quality(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        await db.execute(
            text(
                """
                SELECT
                    MIN(village) AS village,
                    COUNT(*) AS total_parcels,
                    SUM(CASE WHEN cadastral_verified THEN 1 ELSE 0 END) AS verified_count,
                    SUM(CASE WHEN COALESCE(is_demo, TRUE) = FALSE THEN 1 ELSE 0 END) AS real_boundary_count,
                    SUM(CASE WHEN ulpin IS NOT NULL AND ulpin NOT LIKE 'UNKN-%' AND ulpin <> '' THEN 1 ELSE 0 END) AS ulpin_present_count,
                    SUM(CASE WHEN ndvi_degradation IS NOT NULL THEN 1 ELSE 0 END) AS ndvi_present_count
                FROM land_parcels
                GROUP BY LOWER(village)
                ORDER BY MIN(village)
                """
            )
        )
    ).mappings().all()

    climate_cnt = (
        await db.execute(text("SELECT COUNT(*) FROM indore_climate_observations WHERE is_demo = FALSE"))
    ).scalar() or 0

    villages = []
    for r in rows:
        total = max(int(r["total_parcels"]), 1)
        verified_pct = round(100.0 * int(r["verified_count"]) / total, 1)
        real_pct = round(100.0 * int(r["real_boundary_count"]) / total, 1)
        ulpin_pct = round(100.0 * int(r["ulpin_present_count"]) / total, 1)
        ndvi_pct = round(100.0 * int(r["ndvi_present_count"]) / total, 1)
        climate_score = 100.0 if climate_cnt > 0 else 0.0
        quality_score = round(
            0.30 * verified_pct + 0.25 * real_pct + 0.20 * ulpin_pct + 0.15 * ndvi_pct + 0.10 * climate_score,
            1,
        )
        missing = []
        if real_pct < 100:
            missing.append("Official digitized cadastral boundaries (currently DEMO BOUNDARY)")
        if verified_pct < 100:
            missing.append("Cadastral verification")
        if ulpin_pct < 100:
            missing.append("ULPIN codes on some parcels")
        if climate_cnt == 0:
            missing.append("Synced Open-Meteo climate archive")

        villages.append(
            {
                "village": r["village"],
                "total_parcels": int(r["total_parcels"]),
                "quality_score": quality_score,
                "verified_pct": verified_pct,
                "real_boundary_pct": real_pct,
                "ulpin_pct": ulpin_pct,
                "ndvi_pct": ndvi_pct,
                "badge": "REAL" if real_pct == 100 else "DEMO",
                "missing_or_unverified": missing,
            }
        )

    return {"district": "Indore", "climate_records_synced": int(climate_cnt), "villages": villages}


@router.get("/villages/{village_name}/summary")
async def get_village_combined_summary(
    village_name: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    pattern = f"%{village_name.strip()}%"
    row = (
        await db.execute(
            text(
                """
                SELECT
                    COUNT(*) AS parcel_count,
                    COALESCE(SUM(area_hectares), 0) AS total_area_ha,
                    SUM(CASE WHEN cadastral_verified THEN 1 ELSE 0 END) AS verified_count,
                    SUM(CASE WHEN COALESCE(is_demo, TRUE) = FALSE THEN 1 ELSE 0 END) AS real_count,
                    (
                        SELECT COUNT(*) FROM court_cases cc
                        JOIN land_parcels lp2 ON cc.parcel_id = lp2.parcel_id
                        WHERE LOWER(lp2.village) LIKE LOWER(:v_pat) AND cc.status = 'PENDING'
                    ) AS pending_cases
                FROM land_parcels
                WHERE LOWER(village) LIKE LOWER(:v_pat)
                """
            ),
            {"v_pat": pattern},
        )
    ).mappings().first()

    if not row or int(row["parcel_count"] or 0) == 0:
        raise HTTPException(status_code=404, detail=f"Village '{village_name}' not found in Indore district.")

    masked = current_user.role in MASKED_ROLES
    return {
        "district": "Indore",
        "village": village_name.strip(),
        "parcel_count": int(row["parcel_count"]),
        "total_area_hectares": round(float(row["total_area_ha"]), 4),
        "verified_count": int(row["verified_count"]),
        "badge": "REAL" if int(row["real_count"]) == int(row["parcel_count"]) else "DEMO",
        "pending_cases": None if masked else int(row["pending_cases"] or 0),
        "cases_masked": masked,
        "mask_reason": "hidden for your role" if masked else None,
        "official_links": {
            "mp_bhulekh": "https://mpbhulekh.gov.in/",
            "ecourts": "https://services.ecourts.gov.in/ecourtindia_v6/",
        },
    }
