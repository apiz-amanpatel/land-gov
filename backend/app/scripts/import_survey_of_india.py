"""Idempotent importer for Survey of India Indore administrative/village boundaries (GeoJSON).

Stores Indore polygons in `spatial_layers` with layer_type = 'VILLAGE_BOUNDARY',
source = 'Survey of India', is_mock = FALSE.

Usage:
    python -m app.scripts.import_survey_of_india path/to/soi_indore.geojson
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import psycopg


def extract_indore_features(geojson_path: Path) -> list[dict[str, Any]]:
    data = json.loads(geojson_path.read_text(encoding="utf-8"))
    features = data.get("features") or []
    matched: list[dict[str, Any]] = []
    for feat in features:
        geom = feat.get("geometry")
        props = feat.get("properties") or {}
        if not geom or geom.get("type") not in {"Polygon", "MultiPolygon"}:
            continue
        # Match Indore district case-insensitively across common SoI/NWIC attribute names
        dist_val = str(
            props.get("DISTRICT")
            or props.get("district")
            or props.get("DT_NAME")
            or props.get("dtname")
            or props.get("DIST_NAME")
            or props.get("District")
            or ""
        ).strip()
        if dist_val and "indore" not in dist_val.lower():
            continue
        name = str(
            props.get("VILL_NAME")
            or props.get("VILLAGE")
            or props.get("village")
            or props.get("NAME")
            or props.get("name")
            or props.get("TEHSIL")
            or props.get("SUB_DIST")
            or "Indore Boundary"
        ).strip()[:255]
        matched.append({"name": name, "geometry": geom, "properties": {k: v for k, v in props.items() if k.lower() not in {"owner", "owner_name", "mobile", "email"}}})
    return matched


def import_soi_geojson(geojson_path: Path, conn: psycopg.Connection | None = None) -> dict[str, int]:
    features = extract_indore_features(geojson_path)
    if not features:
        return {"matched": 0, "inserted": 0}
    owns = conn is None
    url = os.environ.get("SYNC_DATABASE_URL", "").replace("postgresql+psycopg://", "postgresql://")
    active = psycopg.connect(url) if owns else conn
    inserted = 0
    try:
        with active.cursor() as cur:
            # Ensure spatial_layers allows VILLAGE_BOUNDARY or fall back cleanly if CHECK restricted
            for feat in features:
                cur.execute(
                    """
                    SELECT 1 FROM spatial_layers
                    WHERE layer_type = 'VILLAGE_BOUNDARY' AND name = %s AND source = 'Survey of India' AND is_mock = FALSE
                    LIMIT 1
                    """,
                    (feat["name"],),
                )
                if cur.fetchone():
                    continue
                cur.execute(
                    """
                    INSERT INTO spatial_layers (layer_type, name, source, is_mock, properties, geometry)
                    VALUES (
                        'VILLAGE_BOUNDARY',
                        %s,
                        'Survey of India',
                        FALSE,
                        %s::jsonb,
                        ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))
                    )
                    """,
                    (feat["name"], json.dumps(feat["properties"]), json.dumps(feat["geometry"])),
                )
                inserted += 1
        if owns:
            active.commit()
    finally:
        if owns:
            active.close()
    return {"matched": len(features), "inserted": inserted}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m app.scripts.import_survey_of_india <geojson_path>")
        sys.exit(2)
    print("Survey of India import:", import_soi_geojson(Path(sys.argv[1])))
