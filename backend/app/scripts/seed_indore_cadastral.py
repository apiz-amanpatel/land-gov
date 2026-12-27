"""Contiguous shared-boundary demo cadastral seeder for Indore District.

Replaces the random hexagon generator.
- Keeps original seeded parcels A, B, and C untouched so DHI stays 1.898.
- Builds contiguous, shared-boundary polygons (zero gaps, zero overlaps)
  aligned along Indore road/canal axes across 4 villages:
  Rau, Bijalpura, Hukmakhedi, and Rangwasa.
- Every demo parcel is explicitly marked DEMO BOUNDARY (is_demo = TRUE).
"""

import os
import psycopg

SYNC_DATABASE_URL = os.environ.get(
    "SYNC_DATABASE_URL",
    "postgresql://landgov:change-me-local@db:5432/landgov",
).replace("postgresql+psycopg://", "postgresql://")

VILLAGE_BLOCKS = [
    # (village_name, base_lon, base_lat, cols, rows, dx, dy, khasra_start)
    ("Rau", 75.7860, 22.6455, 6, 5, 0.0026, 0.0020, 101),
    ("Bijalpura", 75.8120, 22.6460, 6, 5, 0.0024, 0.0019, 201),
    ("Hukmakhedi", 75.8330, 22.6590, 6, 5, 0.0022, 0.0018, 301),
    ("Rangwasa", 75.7860, 22.6250, 6, 5, 0.0026, 0.0019, 401),
]

LAND_USES = [
    "AGRICULTURAL",
    "AGRICULTURAL",
    "PERI_URBAN",
    "RESIDENTIAL",
    "COMMERCIAL",
]


def build_shared_grid_vertices(base_lon: float, base_lat: float, cols: int, rows: int, dx: float, dy: float):
    """Build a slightly skewed road/canal-aligned vertex lattice so adjacent parcels share exact edges."""
    verts = {}
    for r in range(rows + 1):
        for c in range(cols + 1):
            # Gentle deterministic skew along NH-52 / canal axis; interior vertices shared by 4 neighbors
            skew_lon = r * 0.00025
            skew_lat = c * 0.00018
            lon = round(base_lon + c * dx + skew_lon, 6)
            lat = round(base_lat + r * dy + skew_lat, 6)
            verts[(r, c)] = (lon, lat)
    return verts


def seed_indore_cadastral() -> None:
    if os.environ.get("INCLUDE_DEMO_GRIDS", "0") != "1":
        print(
            "Skipping synthetic floating grid blocks (INCLUDE_DEMO_GRIDS!=1). "
            "Core Rau (mock) parcels A–R remain untouched; import official village GeoJSON via /api/v1/cadastral/import."
        )
        return
    inserted = 0
    with psycopg.connect(SYNC_DATABASE_URL) as conn:
        with conn.cursor() as cur:
            for v_idx, (village, b_lon, b_lat, cols, rows, dx, dy, k_start) in enumerate(VILLAGE_BLOCKS):
                verts = build_shared_grid_vertices(b_lon, b_lat, cols, rows, dx, dy)
                k_num = k_start
                for r in range(rows):
                    for c in range(cols):
                        p0 = verts[(r, c)]
                        p1 = verts[(r, c + 1)]
                        p2 = verts[(r + 1, c + 1)]
                        p3 = verts[(r + 1, c)]
                        wkt = (
                            f"POLYGON(({p0[0]} {p0[1]}, {p1[0]} {p1[1]}, "
                            f"{p2[0]} {p2[1]}, {p3[0]} {p3[1]}, {p0[0]} {p0[1]}))"
                        )
                        khasra = f"{k_num}/{c + 1}"
                        # 14-digit numeric demo ULPIN matching land_parcels_ulpin_check (2309 = Indore demo prefix)
                        ulpin = f"2309{v_idx + 1}{k_num:03d}{r:02d}{c:02d}99"
                        land_use = LAND_USES[(r + c + v_idx) % len(LAND_USES)]
                        owner_count = 1 + ((r * 3 + c) % 4)
                        ndvi_deg = round(0.05 + ((r + c) % 5) * 0.06, 3)
                        dist_infra = round(0.4 + c * 0.35, 2)
                        circle_var = round(8.0 + ((r + v_idx) % 4) * 5.5, 1)
                        canal_irr = 1.0 if r < 2 else 0.0

                        cur.execute(
                            """
                            INSERT INTO land_parcels (
                                ulpin, state_code, district, village, survey_number,
                                khasra_number, land_use, area_hectares, owner_count,
                                cadastral_verified, verification_status, data_source, is_demo,
                                ndvi_degradation, dist_infra_km, circle_rate_var_pct, canal_irrigation,
                                geometry
                            )
                            SELECT
                                %s, 'MP', 'Indore', %s, %s,
                                %s, %s,
                                ROUND((ST_Area(ST_GeomFromText(%s, 4326)::geography) / 10000.0)::numeric, 4),
                                %s,
                                FALSE, 'DEMO_BOUNDARY', 'DEMO BOUNDARY', TRUE,
                                %s, %s, %s, %s,
                                ST_GeomFromText(%s, 4326)
                            WHERE NOT EXISTS (
                                SELECT 1 FROM land_parcels WHERE ulpin = %s
                            )
                            AND NOT EXISTS (
                                SELECT 1 FROM land_parcels
                                WHERE ST_Intersects(geometry, ST_GeomFromText(%s, 4326))
                                  AND ST_Area(ST_Intersection(geometry, ST_GeomFromText(%s, 4326))::geography) > 1.0
                            )
                            """,
                            (
                                ulpin, village, khasra, khasra, land_use, wkt,
                                owner_count, ndvi_deg, dist_infra, circle_var, canal_irr,
                                wkt, ulpin, wkt, wkt,
                            ),
                        )
                        if cur.rowcount > 0:
                            inserted += 1
                    k_num += 1
        conn.commit()
    print(f"Indore contiguous demo cadastral seed complete: +{inserted} DEMO BOUNDARY parcels (A, B, C untouched).")


if __name__ == "__main__":
    seed_indore_cadastral()
