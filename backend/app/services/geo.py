import json
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


def parse_bbox(bbox_str: str) -> tuple[float, float, float, float]:
    parts = [p.strip() for p in bbox_str.split(",")]
    if len(parts) != 4:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="bbox must have 4 comma-separated numbers: minLon,minLat,maxLon,maxLat",
        )
    try:
        min_lon, min_lat, max_lon, max_lat = (float(p) for p in parts)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="bbox values must be valid numbers",
        ) from exc

    if not (-180.0 <= min_lon <= 180.0 and -180.0 <= max_lon <= 180.0):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Longitude must be between -180 and 180",
        )
    if not (-90.0 <= min_lat <= 90.0 and -90.0 <= max_lat <= 90.0):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Latitude must be between -90 and 90",
        )
    if min_lon >= max_lon or min_lat >= max_lat:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="bbox must satisfy minLon < maxLon and minLat < maxLat",
        )

    area_deg2 = (max_lon - min_lon) * (max_lat - min_lat)
    if area_deg2 > 1.0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="bbox area must not exceed 1 square degree",
        )

    return min_lon, min_lat, max_lon, max_lat


def validate_polygon_coordinates(geometry: dict[str, Any]) -> None:
    if geometry.get("type") != "Polygon":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only GeoJSON Polygon geometries are accepted",
        )
    coords = geometry.get("coordinates")
    if not isinstance(coords, list) or len(coords) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Polygon coordinates must be a non-empty list of linear rings",
        )

    for ring in coords:
        if not isinstance(ring, list) or len(ring) < 4:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Each Polygon linear ring must have at least 4 positions",
            )
        for pt in ring:
            if not isinstance(pt, list) or len(pt) < 2:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Each coordinate position must be [lon, lat]",
                )
            lon, lat = pt[0], pt[1]
            if not isinstance(lon, (int, float)) or not isinstance(lat, (int, float)):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Coordinate values must be numeric",
                )
            if not (-180.0 <= lon <= 180.0) or not (-90.0 <= lat <= 90.0):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Coordinates out of range (lon={lon}, lat={lat}); expected EPSG:4326 lon-lat order",
                )
        if ring[0][0] != ring[-1][0] or ring[0][1] != ring[-1][1]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Polygon linear ring must be closed (first and last positions must match)",
            )


async def validate_geometry_in_db(db: AsyncSession, geometry: dict[str, Any]) -> str:
    validate_polygon_coordinates(geometry)
    geojson_str = json.dumps(geometry)

    # Check PostGIS validity and geometry type
    check_sql = text(
        """
        WITH g AS (
            SELECT ST_SetSRID(ST_GeomFromGeoJSON(:geojson), 4326) AS geom
        )
        SELECT
            GeometryType(geom) AS geom_type,
            ST_IsValid(geom) AS is_valid,
            ST_IsValidReason(geom) AS valid_reason,
            ST_Area(geom) AS area_deg2
        FROM g
        """
    )
    try:
        res = await db.execute(check_sql, {"geojson": geojson_str})
        row = res.mappings().one()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid GeoJSON geometry: {exc}",
        ) from exc

    if row["geom_type"] != "POLYGON":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Expected POLYGON geometry, got {row['geom_type']}",
        )
    if not row["is_valid"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid polygon topology: {row['valid_reason']}",
        )
    if row["area_deg2"] is None or row["area_deg2"] <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Polygon must have positive area",
        )

    # Check area overlap with any existing parcel (touching boundaries allowed, interior area overlap rejected)
    overlap_sql = text(
        """
        SELECT ulpin
        FROM land_parcels
        WHERE geometry && ST_SetSRID(ST_GeomFromGeoJSON(:geojson), 4326)
          AND ST_Area(
              ST_Intersection(geometry, ST_SetSRID(ST_GeomFromGeoJSON(:geojson), 4326))
          ) > 0
        LIMIT 1
        """
    )
    overlap_res = await db.execute(overlap_sql, {"geojson": geojson_str})
    overlapping_ulpin = overlap_res.scalar_one_or_none()
    if overlapping_ulpin is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Polygon overlaps existing parcel {overlapping_ulpin}",
        )

    return geojson_str
