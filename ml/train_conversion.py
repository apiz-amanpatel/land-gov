"""Farmland-to-built pressure model on real Indore parcels.

Label: parcel mapped as farmland by Bhuvan SISDP land cover (2016-19) that has Google Open
Buildings (2023) covering at least 10% of it. This is observed building on farmland, NOT a
legal diversion decision. Features use only the 2016-19 map.

Inputs (Indore extracts): indore.parquet (parcels), lulc.parquet, bld.parquet
Run: python ml/train_conversion.py <folder with inputs> <output folder>
"""
import json, sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import shapely
from scipy.ndimage import distance_transform_edt, uniform_filter
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold

CELL = 100.0
SHIP = ["Rau", "Bhicholi Hapsi", "Indore"]  # [] writes all ten tehsils
LAT0 = 22.72
MX, MY = 111320 * np.cos(np.radians(LAT0)), 110750.0
FEATURES = ["d_built", "d_urban", "d_industry_transport", "built_500m", "built_1500m", "d_city", "area_ha"]


def to_m(geoms):
    return shapely.transform(geoms, lambda c: c * [MX, MY])


def read(path, columns):
    t = pq.read_table(path, columns=columns)
    return t, to_m(shapely.from_wkb(np.array(t["geometry"].to_pylist(), dtype=object)))


def features(src: str, chunk: int = 40000) -> pd.DataFrame:
    """Runs in chunks so that 470,000 fields fit in a few GB of memory."""
    lt, cover = read(f"{src}/lulc.parquet", ["REG_DESCRI", "geometry"])
    code = np.array(lt["REG_DESCRI"].to_pylist()).astype(str)
    cover = shapely.make_valid(cover)
    cover_tree = shapely.STRtree(cover)

    # keep only each building's centre and area
    centres, areas = [], []
    for batch in pq.ParquetFile(f"{src}/bld.parquet").iter_batches(100000, columns=["geometry"]):
        g = to_m(shapely.from_wkb(batch.column(0).to_numpy(zero_copy_only=False)))
        centres.append(shapely.get_coordinates(shapely.centroid(g)))
        areas.append(shapely.area(g))
    centres, areas = np.vstack(centres), np.concatenate(areas)
    b_tree = shapely.STRtree(shapely.points(centres))

    # 2016-19 neighbourhood layers on one 100 m grid
    bounds = shapely.total_bounds(cover[cover_tree.query(to_m(shapely.box(75.3, 22.35, 76.25, 23.15)))])
    x0, y0 = max(bounds[0], 75.25 * MX), max(bounds[1], 22.30 * MY)
    nx = int((min(bounds[2], 76.30 * MX) - x0) / CELL) + 1
    ny = int((min(bounds[3], 23.20 * MY) - y0) / CELL) + 1

    def mask(prefixes):
        m = np.zeros((ny, nx), bool)
        tree = shapely.STRtree(cover[np.char.startswith(code, prefixes)])
        for r in range(0, ny, 100):
            gx, gy = np.meshgrid(x0 + CELL * np.arange(nx), y0 + CELL * np.arange(r, min(r + 100, ny)))
            hit, _ = tree.query(shapely.points(gx.ravel(), gy.ravel()), predicate="within")
            m[r:r + gx.shape[0]].ravel()[hit] = True
        return m

    built = mask("BU")
    layers = {"d_built": (distance_transform_edt(~built) * CELL).astype(np.float32)}
    layers["d_urban"] = (distance_transform_edt(~mask("BUUR")) * CELL).astype(np.float32)
    layers["d_industry_transport"] = (distance_transform_edt(~(mask("BUIA") | mask("BUTR"))) * CELL).astype(np.float32)
    for name, metres in (("built_500m", 500), ("built_1500m", 1500)):
        layers[name] = uniform_filter(built.astype(np.float32), size=int(2 * metres / CELL))

    parts = []
    cols = ["ulpin", "parcel_no", "village_lgd_code", "village_name_en", "tehsil_name_en", "geometry"]
    for batch in pq.ParquetFile(f"{src}/indore.parquet").iter_batches(chunk, columns=cols):
        df = batch.to_pandas()
        wkb = df.pop("geometry").to_numpy()
        parcels = shapely.make_valid(to_m(shapely.from_wkb(wkb)))
        point = shapely.point_on_surface(parcels)
        xy = shapely.get_coordinates(point)
        area = shapely.area(parcels)
        df["area_ha"] = area / 1e4
        pi, ci = cover_tree.query(point, predicate="within")
        cls = np.full(len(df), "", dtype=object)
        cls[pi] = code[ci]
        df["cover"] = cls
        qi, bi = b_tree.query(parcels, predicate="contains")
        covered = np.bincount(qi, weights=areas[bi], minlength=len(df))
        df["building_share"] = np.clip(covered / np.maximum(area, 1), 0, 1)
        col = np.clip(((xy[:, 0] - x0) / CELL).round().astype(int), 0, nx - 1)
        row = np.clip(((xy[:, 1] - y0) / CELL).round().astype(int), 0, ny - 1)
        for name, layer in layers.items():
            df[name] = layer[row, col]
        df["d_city"] = np.hypot(xy[:, 0] - 75.8577 * MX, xy[:, 1] - 22.7196 * MY)
        df["wkb"] = [w.hex() for w in wkb]
        parts.append(df)
    return pd.concat(parts, ignore_index=True)


def main(src: str, out: str) -> None:
    cache = Path(src) / "parcel_features.parquet"   # the slow spatial step runs once
    if not cache.exists():
        features(src).to_parquet(cache)
    df = pd.read_parquet(cache)
    farm = df.cover.str.startswith("AL") & (df.area_ha >= 0.02)
    d = df[farm].reset_index(drop=True)
    y = (d.building_share >= 0.10).astype(int).to_numpy()
    X = d[FEATURES].to_numpy()

    def gb():
        return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_leaf_nodes=15,
                                              min_samples_leaf=200, l2_regularization=1.0, random_state=0)

    pred, base = np.zeros(len(d)), np.zeros(len(d))
    for tr, te in GroupKFold(5).split(X, y, d.village_lgd_code):   # whole villages held out
        pred[te] = gb().fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
        base[te] = LogisticRegression().fit(np.log1p(X[tr, :1]), y[tr]).predict_proba(np.log1p(X[te, :1]))[:, 1]

    def score(p, m=slice(None)):
        return {"auc": round(float(roc_auc_score(y[m], p[m])), 4),
                "average_precision": round(float(average_precision_score(y[m], p[m])), 4),
                "brier": round(float(brier_score_loss(y[m], p[m])), 4)}

    tehsils = {}
    for name in ("Sanwer", "Depalpur", "Mhow"):
        te = (d.tehsil_name_en == name).to_numpy()
        p = gb().fit(X[~te], y[~te]).predict_proba(X[te])[:, 1]
        tehsils[name] = {"auc": round(float(roc_auc_score(y[te], p)), 4), "n": int(te.sum())}

    top = pred >= np.quantile(pred, 0.9)
    card = {"task": "building on land mapped as farmland (observed, not legal diversion)",
            "parcels_total": len(df), "farmland_parcels": len(d), "positive_rate": round(float(y.mean()), 4),
            "village_holdout": score(pred), "baseline_distance_only": score(base),
            "tehsil_holdout": tehsils, "share_positive_in_top_10_percent": round(float(y[top].mean()), 4),
            "limits": ["Land cover 2016-19 (10k) can miss small existing houses, so some positives are old buildings",
                       "Buildings are machine-detected", "Not tested on a later period",
                       "Pressure ranking, not a probability of future conversion"]}
    json.dump(card, open(f"{out}/conversion_card.json", "w"), indent=1)
    model = gb().fit(X, y)
    joblib.dump(model, f"{out}/conversion.joblib", compress=3)

    # out-of-village scores for every farmland parcel
    df["pressure"] = np.nan
    df.loc[farm.to_numpy(), "pressure"] = pred
    table = df[["ulpin", "parcel_no", "village_lgd_code", "village_name_en", "tehsil_name_en", "cover",
                "area_ha", "building_share", "pressure", "wkb"]]
    # the whole district is over GitHub's file limit, so the repository ships the tehsils around the city
    table = table[table.tehsil_name_en.isin(SHIP)] if SHIP else table
    table.round({"area_ha": 4, "building_share": 3, "pressure": 4}).to_csv(
        "backend/app/field_data/indore_parcels.csv.gz", index=False)
    print(json.dumps(card, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
