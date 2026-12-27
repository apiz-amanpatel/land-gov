"""Download the Indore extracts used by train_conversion.py (several hundred MB).

Sources, all re-published by github.com/ramSeraph:
  khasra fields   MP Bhulekh WebGIS          (indian_cadastrals)
  land cover      Bhuvan SISDP 10k, 2016-19  (indian_land_features)
  buildings       Google Open Buildings 2023 (indian_buildings, CC BY 4.0 / ODbL)
Run: python ml/fetch_indore_data.py /tmp/indore
"""
import re, sys, urllib.request
from pathlib import Path

import fsspec
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

BOX = (75.3, 22.35, 76.25, 23.15)  # xmin, ymin, xmax, ymax around Indore district
GH = "https://github.com/ramSeraph"


def assets(repo: str, tag: str, pattern: str) -> list[str]:
    html = urllib.request.urlopen(f"{GH}/{repo}/releases/expanded_assets/{tag}").read().decode()
    return [f"{GH}/{repo}/releases/download/{tag}/{n}" for n in sorted(set(re.findall(rf'download/{tag}/({pattern})"', html)))]


def pull(urls: list[str], columns: list[str], out: Path, keep) -> None:
    writer, total = None, 0
    for url in urls:
        with fsspec.open(url, "rb", block_size=8 * 2**20) as f:
            file = pq.ParquetFile(f)
            meta = file.metadata
            col = {meta.row_group(0).column(i).path_in_schema: i for i in range(meta.num_columns)}
            for g in range(meta.num_row_groups):
                stat = lambda c: meta.row_group(g).column(col[c]).statistics
                if not (stat("bbox.xmin").min < BOX[2] and stat("bbox.xmax").max > BOX[0]
                        and stat("bbox.ymin").min < BOX[3] and stat("bbox.ymax").max > BOX[1]):
                    continue
                table = keep(file.read_row_group(g, columns=columns))
                if table.num_rows:
                    writer = writer or pq.ParquetWriter(out, table.schema)
                    writer.write_table(table)
                    total += table.num_rows
    writer.close()
    print(out.name, total)


def inside_box(table: pa.Table) -> pa.Table:
    b = table["bbox"].combine_chunks()
    mask = pc.and_(pc.and_(pc.greater_equal(b.field("xmax"), BOX[0]), pc.less_equal(b.field("xmin"), BOX[2])),
                   pc.and_(pc.greater_equal(b.field("ymax"), BOX[1]), pc.less_equal(b.field("ymin"), BOX[3])))
    return table.filter(mask).drop(["bbox"])


def main(folder: str) -> None:
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    pull(assets("indian_cadastrals", "madhya-pradesh", r"MPBhulekh_MP_Survey_Cadastrals\.\d+\.parquet"),
         ["ulpin", "parcel_no", "district_name_en", "tehsil_name_en", "village_name_en", "village_lgd_code",
          "geometry", "bbox"], out / "indore.parquet",
         lambda t: t.filter(pc.equal(t["district_name_en"], "Indore")).drop(["bbox", "district_name_en"]))
    pull(assets("indian_land_features", "landuse", r"Bhuvan_SISDP_Phase2_LULC_10k_2016-2019\.\d+\.parquet"),
         ["REG_DESCRI", "geometry", "bbox"], out / "lulc.parquet", inside_box)
    pull(assets("indian_buildings", "GOBI-2023", r"[^\"]+\.parquet"),
         ["confidence", "geometry", "bbox"], out / "bld.parquet",
         lambda t: inside_box(t.filter(pc.greater_equal(t["confidence"], 0.7))).select(["geometry"]))


if __name__ == "__main__":
    main(sys.argv[1])
