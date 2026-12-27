"""Enrich Google Earth Engine Indore diversion CSV with PostGIS proximity & real climate/circle rates.

Inputs:
  --input-csv          GEE export CSV (lon, lat, diverted_label, ndvi_degradation, slope_deg, ...)
  --circle-rates-csv   Optional MP IGR / Sampada CSV (village, lat, lon, circle_rate_var_pct)
  --climate-csv        Optional Open-Meteo ERA5 CSV (default: data/indore_climate_1991_2025.csv)
  --output-csv         Enriched CSV ready for app.scripts.train_diversion_ml

Governance rules:
  - Fails clearly if PostGIS spatial_layers lacks ROAD features (run fetch_osm_layers first).
  - Never fabricates MP IGR circle-rate changes; if --circle-rates-csv is omitted, writes 0.0
    and records circle_rate_source='NOT_PROVIDED_DEFAULT_ZERO'.
  - Computes real dist_infra_km (km to nearest ROAD) and canal_irrigation (1.0 if within 1 km
    of a CANAL or WATER_BODY, else 0.0) in EPSG:4326 geography meters.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import pandas as pd

REQUIRED_RAW_COLS = {"lon", "lat", "diverted_label", "ndvi_degradation", "slope_deg"}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(math.sqrt(a))


def compute_rainfall_anomaly_from_climate_csv(climate_csv: Path, target_year: int = 2025) -> float | None:
    """Compute annual rainfall anomaly (target_year minus mean of prior years) from Open-Meteo ERA5 CSV."""
    if not climate_csv.exists():
        return None
    clim = pd.read_csv(climate_csv)
    if "time" not in clim.columns or "precipitation_sum" not in clim.columns:
        return None
    clim["year"] = pd.to_datetime(clim["time"]).dt.year
    annual = clim.groupby("year")["precipitation_sum"].sum()
    if target_year not in annual.index:
        return None
    baseline = annual[annual.index < target_year]
    if baseline.empty:
        return None
    return round(float(annual.loc[target_year] - baseline.mean()), 2)


def join_circle_rates(
    df: pd.DataFrame,
    circle_rates_csv: Path | None,
    max_match_km: float = 5.0,
) -> tuple[pd.Series, str]:
    """Attach nearest real MP IGR circle_rate_var_pct within max_match_km, else 0.0."""
    if circle_rates_csv is None or not circle_rates_csv.exists():
        return pd.Series(0.0, index=df.index), "NOT_PROVIDED_DEFAULT_ZERO"

    cr = pd.read_csv(circle_rates_csv)
    required = {"lat", "lon", "circle_rate_var_pct"}
    if not required.issubset(cr.columns) or cr.dropna(subset=list(required)).empty:
        return pd.Series(0.0, index=df.index), "EMPTY_OR_MISSING_COLS_DEFAULT_ZERO"

    cr = cr.dropna(subset=list(required)).reset_index(drop=True)
    vals: list[float] = []
    matched = 0
    for row in df.itertuples(index=False):
        best_dist = float("inf")
        best_val = 0.0
        for c in cr.itertuples(index=False):
            d = haversine_km(float(row.lat), float(row.lon), float(c.lat), float(c.lon))
            if d < best_dist:
                best_dist = d
                best_val = float(c.circle_rate_var_pct)
        if best_dist <= max_match_km:
            vals.append(round(best_val, 3))
            matched += 1
        else:
            vals.append(0.0)
    return pd.Series(vals, index=df.index), f"MP_IGR_MATCHED_{matched}_OF_{len(df)}"


def query_postgis_proximity(df: pd.DataFrame) -> tuple[list[float], list[float]]:
    """Compute real dist_infra_km (nearest ROAD) and canal_irrigation (<=1 km to CANAL/WATER_BODY)."""
    from sqlalchemy import text

    from app.core.database import SyncSessionLocal

    dist_road_km: list[float] = []
    canal_flags: list[float] = []

    with SyncSessionLocal() as db:
        road_count = (
            db.execute(text("SELECT COUNT(*) FROM spatial_layers WHERE layer_type = 'ROAD'")).scalar()
            or 0
        )
        if road_count == 0:
            raise RuntimeError(
                "PostGIS spatial_layers has 0 ROAD features. "
                "Run `python -m app.scripts.fetch_osm_layers` first before enriching features."
            )

        has_water = (
            db.execute(
                text(
                    "SELECT COUNT(*) FROM spatial_layers "
                    "WHERE layer_type IN ('CANAL', 'WATER_BODY')"
                )
            ).scalar()
            or 0
        ) > 0

        for row in df.itertuples(index=False):
            pt_wkt = f"SRID=4326;POINT({float(row.lon)} {float(row.lat)})"
            d_m = db.execute(
                text(
                    """
                    SELECT MIN(ST_Distance(geometry::geography, ST_GeomFromEWKT(:pt)::geography))
                    FROM spatial_layers
                    WHERE layer_type = 'ROAD'
                    """
                ),
                {"pt": pt_wkt},
            ).scalar()
            dist_road_km.append(round(float(d_m) / 1000.0, 4) if d_m is not None else 99.0)

            if has_water:
                w_m = db.execute(
                    text(
                        """
                        SELECT MIN(ST_Distance(geometry::geography, ST_GeomFromEWKT(:pt)::geography))
                        FROM spatial_layers
                        WHERE layer_type IN ('CANAL', 'WATER_BODY')
                        """
                    ),
                    {"pt": pt_wkt},
                ).scalar()
                canal_flags.append(1.0 if (w_m is not None and float(w_m) <= 1000.0) else 0.0)
            else:
                canal_flags.append(0.0)

    return dist_road_km, canal_flags


def enrich(
    input_csv: Path,
    output_csv: Path,
    circle_rates_csv: Path | None = None,
    climate_csv: Path | None = None,
) -> dict:
    if not input_csv.exists():
        raise FileNotFoundError(
            f"Raw GEE export CSV not found at {input_csv}. "
            "Run backend/app/scripts/gee_indore_diversion_export.js in Google Earth Engine first."
        )

    df = pd.read_csv(input_csv)
    missing = sorted(REQUIRED_RAW_COLS - set(df.columns))
    if missing:
        raise ValueError(f"Missing required columns in {input_csv}: {missing}")

    df = df.dropna(subset=list(REQUIRED_RAW_COLS)).copy()
    dist_km, canal = query_postgis_proximity(df)
    df["dist_infra_km"] = dist_km
    df["canal_irrigation"] = canal

    cr_series, cr_source = join_circle_rates(df, circle_rates_csv)
    df["circle_rate_var_pct"] = cr_series
    df["circle_rate_source"] = cr_source

    if "rainfall_anomaly_mm" not in df.columns or df["rainfall_anomaly_mm"].isna().all():
        fallback_anom = (
            compute_rainfall_anomaly_from_climate_csv(climate_csv) if climate_csv else None
        )
        if fallback_anom is None:
            raise ValueError(
                "rainfall_anomaly_mm is missing in input CSV and could not be computed from --climate-csv."
            )
        df["rainfall_anomaly_mm"] = fallback_anom
        rain_source = f"OPEN_METEO_ERA5_CSV ({fallback_anom} mm)"
    else:
        rain_source = "GEE_CHIRPS_V3"

    df["rainfall_source"] = rain_source
    df["diverted_label"] = df["diverted_label"].astype(int)

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_csv, index=False)

    summary = {
        "rows_written": int(len(df)),
        "label_counts": {str(k): int(v) for k, v in df["diverted_label"].value_counts().sort_index().items()},
        "circle_rate_source": cr_source,
        "rainfall_source": rain_source,
        "output_csv": str(output_csv),
    }
    print(f"Enriched {len(df)} rows -> {output_csv}")
    print(f"Circle-rate source: {cr_source} | Rainfall source: {rain_source}")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-csv", type=Path, required=True)
    parser.add_argument("--output-csv", type=Path, required=True)
    parser.add_argument("--circle-rates-csv", type=Path, default=None)
    parser.add_argument("--climate-csv", type=Path, default=None)
    args = parser.parse_args()
    enrich(args.input_csv, args.output_csv, args.circle_rates_csv, args.climate_csv)
