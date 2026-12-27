"""Import one real Indore village administrative boundary (Rau, OSM osm_id=16636170, ODbL 1.0).

Explicitly tagged is_mock = FALSE with source = 'OpenStreetMap (ODbL 1.0)'.
Does NOT touch land_parcels (demo A-R Rau (mock) stays intact so DHI = 1.898).
This is an administrative town/village boundary — NOT an official MP Bhulekh khasra map.
"""

import json
import os
from pathlib import Path

import psycopg

SYNC_DATABASE_URL = os.environ.get(
    "SYNC_DATABASE_URL",
    "postgresql://landgov:change-me-local@db:5432/landgov",
).replace("postgresql+psycopg://", "postgresql://")

GEOJSON_PATH = Path(__file__).resolve().parents[3] / "db" / "seed" / "rau_osm_boundary.geojson"


def import_rau_boundary() -> None:
    fc = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    feat = fc["features"][0]
    props = feat["properties"]
    geom_json = json.dumps(feat["geometry"])

    with psycopg.connect(SYNC_DATABASE_URL) as conn:
        with conn.cursor() as cur:
            # Remove prior copy of this exact real OSM boundary (idempotent)
            cur.execute(
                "DELETE FROM spatial_layers WHERE layer_type = 'VILLAGE_BOUNDARY' AND is_mock = FALSE AND name = %s",
                (props["name"],),
            )
            cur.execute(
                """
                INSERT INTO spatial_layers (layer_type, name, source, is_mock, properties, geometry)
                VALUES ('VILLAGE_BOUNDARY', %s, %s, FALSE, CAST(%s AS jsonb), ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))
                """,
                (
                    props["name"],
                    "OpenStreetMap Nominatim (ODbL 1.0)",
                    json.dumps(
                        {
                            "osm_id": props["osm_id"],
                            "osm_type": props["osm_type"],
                            "display_name": props["display_name"],
                            "licence": props["licence"],
                            "note": "Real administrative boundary (not official Bhulekh khasra polygons).",
                        }
                    ),
                    geom_json,
                ),
            )
        conn.commit()
    print(f"Imported REAL village boundary: {props['name']} (osm_id={props['osm_id']}, ODbL 1.0).")


if __name__ == "__main__":
    import_rau_boundary()
