"""Fetch OpenStreetMap context layers around Rau, Indore into spatial_layers.

Fetches roads, canals, water bodies, and public facilities from Overpass API
with OpenStreetMap attribution, plus 4 mock village boundary polygons.
Falls back to clearly labeled mock features if Overpass is unreachable.

Usage:
    docker compose exec backend python -m app.scripts.fetch_osm_layers
"""

import json
import urllib.parse
import urllib.request

from sqlalchemy import text

from app.core.database import SyncSessionLocal

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
BBOX = "22.620,75.780,22.665,75.830"

MOCK_VILLAGE_BOUNDARIES = [
    ("Rau (Mock)", "POLYGON((75.785 22.6435, 75.804 22.6435, 75.804 22.6605, 75.785 22.6605, 75.785 22.6435))"),
    ("Bijalpura (Mock)", "POLYGON((75.806 22.6435, 75.825 22.6435, 75.825 22.6605, 75.806 22.6605, 75.806 22.6435))"),
    ("Hukmakhedi (Mock)", "POLYGON((75.785 22.6240, 75.804 22.6240, 75.804 22.6410, 75.785 22.6410, 75.785 22.6240))"),
    ("Rangwasa (Mock)", "POLYGON((75.806 22.6240, 75.825 22.6240, 75.825 22.6410, 75.806 22.6410, 75.806 22.6240))"),
]

FALLBACK_MOCK_FEATURES = [
    ("ROAD", "AB Road / NH-52 Corridor (Mock)", "LINESTRING(75.785 22.626, 75.803 22.641, 75.822 22.658)", {"highway": "primary"}),
    ("ROAD", "Rau-Rangwasa Link Road (Mock)", "LINESTRING(75.788 22.642, 75.822 22.642)", {"highway": "secondary"}),
    ("CANAL", "Rau Minor Irrigation Canal (Mock)", "LINESTRING(75.786 22.633, 75.805 22.634, 75.824 22.631)", {"waterway": "canal"}),
    ("WATER_BODY", "Rau Talab Pond (Mock)", "POLYGON((75.799 22.635, 75.801 22.635, 75.801 22.637, 75.799 22.637, 75.799 22.635))", {"natural": "water"}),
    ("PUBLIC_FACILITY", "Primary Health Centre, Rau (Mock)", "POINT(75.8025 22.6430)", {"amenity": "hospital"}),
    ("PUBLIC_FACILITY", "Govt. Higher Secondary School (Mock)", "POINT(75.7960 22.6490)", {"amenity": "school"}),
    ("PUBLIC_FACILITY", "Tehsil Revenue Office (Mock)", "POINT(75.8120 22.6480)", {"amenity": "townhall"}),
]


def _query_overpass() -> list[dict]:
    query = f"""
    [out:json][timeout:25];
    (
      way["highway"~"primary|secondary|tertiary"]({BBOX});
      way["waterway"~"canal|river|stream"]({BBOX});
      way["natural"="water"]({BBOX});
      node["amenity"~"school|hospital|clinic|townhall|police"]({BBOX});
    );
    out geom;
    """
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    req = urllib.request.Request(
        OVERPASS_URL,
        data=data,
        headers={"User-Agent": "LandGov-Platform-Academic-Prototype/1.0"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return payload.get("elements", [])


def _element_to_record(el: dict) -> tuple[str, str, str, dict] | None:
    tags = el.get("tags", {})
    name = (
        tags.get("name")
        or tags.get("highway")
        or tags.get("waterway")
        or tags.get("amenity")
        or "Unnamed OSM Feature"
    )

    if el.get("type") == "node" and "lat" in el and "lon" in el:
        wkt = f"POINT({el['lon']} {el['lat']})"
        return ("PUBLIC_FACILITY", name, wkt, tags)

    geom = el.get("geometry") or []
    if len(geom) < 2:
        return None
    coords = ", ".join(f"{pt['lon']} {pt['lat']}" for pt in geom)

    if "highway" in tags:
        return ("ROAD", name, f"LINESTRING({coords})", tags)
    if "waterway" in tags:
        return ("CANAL", name, f"LINESTRING({coords})", tags)
    if tags.get("natural") == "water" and len(geom) >= 4:
        if geom[0] != geom[-1]:
            coords = f"{coords}, {geom[0]['lon']} {geom[0]['lat']}"
        return ("WATER_BODY", name, f"POLYGON(({coords}))", tags)
    return None


def main() -> None:
    with SyncSessionLocal() as db:
        v_added = 0
        for name, wkt in MOCK_VILLAGE_BOUNDARIES:
            exists = db.execute(
                text("SELECT 1 FROM spatial_layers WHERE layer_type = 'VILLAGE_BOUNDARY' AND name = :n"),
                {"n": name},
            ).scalar_one_or_none()
            if exists is None:
                db.execute(
                    text(
                        """
                        INSERT INTO spatial_layers (layer_type, name, source, is_mock, properties, geometry)
                        VALUES ('VILLAGE_BOUNDARY', :n, 'Mock Village Boundary', TRUE, '{"mock": true}'::jsonb, ST_GeomFromText(:wkt, 4326))
                        """
                    ),
                    {"n": name, "wkt": wkt},
                )
                v_added += 1

        osm_added = 0
        try:
            elements = _query_overpass()
            for el in elements[:250]:
                rec = _element_to_record(el)
                if not rec:
                    continue
                ltype, name, wkt, props = rec
                db.execute(
                    text(
                        """
                        INSERT INTO spatial_layers (layer_type, name, source, is_mock, properties, geometry)
                        VALUES (:lt, :n, 'OpenStreetMap contributors (ODbL)', FALSE, CAST(:p AS jsonb), ST_GeomFromText(:wkt, 4326))
                        """
                    ),
                    {"lt": ltype, "n": name[:250], "p": json.dumps(props), "wkt": wkt},
                )
                osm_added += 1
            print(f"Fetched and stored {osm_added} OpenStreetMap features (+{v_added} mock village boundaries).")
        except Exception as exc:
            print(f"Overpass API unavailable ({exc}); seeding clearly labeled mock context layers instead.")
            for ltype, name, wkt, props in FALLBACK_MOCK_FEATURES:
                exists = db.execute(
                    text("SELECT 1 FROM spatial_layers WHERE layer_type = :lt AND name = :n"),
                    {"lt": ltype, "n": name},
                ).scalar_one_or_none()
                if exists is None:
                    db.execute(
                        text(
                            """
                            INSERT INTO spatial_layers (layer_type, name, source, is_mock, properties, geometry)
                            VALUES (:lt, :n, 'Mock Context Layer', TRUE, CAST(:p AS jsonb), ST_GeomFromText(:wkt, 4326))
                            """
                        ),
                        {"lt": ltype, "n": name, "p": json.dumps(props), "wkt": wkt},
                    )
                    osm_added += 1
            print(f"Seeded {osm_added} mock context features (+{v_added} mock village boundaries).")

        db.commit()


if __name__ == "__main__":
    main()
