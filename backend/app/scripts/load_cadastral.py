"""Load real fields, and court cases once you have them.

python -m app.scripts.load_cadastral                      (file shipped in backend/app/field_data)
python -m app.scripts.load_cadastral --cases cases.csv    (template in backend/app/field_data)
"""
import csv, gzip, os, sys
from pathlib import Path

import psycopg

DATA = Path(__file__).resolve().parents[1] / "field_data"
CASE_COLUMNS = ["case_number", "court_name", "ulpin", "status", "filing_date", "outcome", "source"]


def connect():
    return psycopg.connect(os.environ["SYNC_DATABASE_URL"].replace("+psycopg", ""))


def load_fields(path: Path) -> int:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE s (ulpin text, parcel_no text, village_lgd_code text, village text,"
                    " tehsil text, cover text, area_ha float8, share float8, pressure float8, wkb text)")
        with gzip.open(path, "rt", encoding="utf-8") as f, cur.copy("COPY s FROM STDIN WITH (FORMAT csv, HEADER)") as cp:
            while block := f.read(1 << 20):
                cp.write(block)
        cur.execute("TRUNCATE cadastral_fields")
        cur.execute("INSERT INTO cadastral_fields (ulpin, khasra_no, village_code, village, tehsil,"
                    " land_cover_2016_19, area_ha, building_share_2023, pressure, geometry)"
                    " SELECT ulpin, parcel_no, village_lgd_code, village, tehsil, cover, area_ha, share, pressure,"
                    " ST_MakeValid(ST_SetSRID(ST_GeomFromWKB(decode(wkb, 'hex')), 4326)) FROM s")
        return cur.rowcount


def load_cases(path: Path) -> int:
    with path.open(encoding="utf-8-sig", newline="") as f, connect() as conn, conn.cursor() as cur:
        rows = [[(r.get(c) or "").strip() or None for c in CASE_COLUMNS] for r in csv.DictReader(f)]
        cur.executemany(f"INSERT INTO field_court_cases ({','.join(CASE_COLUMNS)}) VALUES (%s,%s,%s,%s,%s,%s,%s)"
                        " ON CONFLICT DO NOTHING", rows)
        return len(rows)


if __name__ == "__main__":
    if "--cases" in sys.argv:
        print("cases read:", load_cases(Path(sys.argv[sys.argv.index("--cases") + 1])))
    else:
        print("fields loaded:", load_fields(DATA / "indore_parcels.csv.gz"))
