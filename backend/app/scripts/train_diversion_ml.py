"""Supervised Land Diversion Risk Trainer (Indore District).

Trains a scikit-learn HistGradientBoostingClassifier on labeled land-use transition CSV data
(e.g., Google Dynamic World 2020->2025 Ag-to-BuiltUp transitions + Sentinel-2 SCL NDVI +
SRTM slope + CHIRPS v3 rainfall anomaly + PostGIS OSM proximity).

IMPORTANT GOVERNANCE RULE:
- Never trains on fabricated court cases or mock DHI labels.
- Keeps deterministic Eq. 3.1 (Diversion) and Eq. 3.2 (DHI = 1.898) intact as baselines.
- Writes <models-dir>/diversion_ml_latest.joblib and <models-dir>/diversion_ml_card.json.
- GET /api/v1/models/cards automatically surfaces diversion_ml_card.json once trained.

Expected CSV columns (provide via --input-csv):
  ndvi_degradation, dist_infra_km, circle_rate_var_pct, canal_irrigation,
  slope_deg, rainfall_anomaly_mm, diverted_label (0 or 1)
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import train_test_split

FEATURES = [
    "ndvi_degradation",
    "dist_infra_km",
    "circle_rate_var_pct",
    "canal_irrigation",
    "slope_deg",
    "rainfall_anomaly_mm",
]
TARGET = "diverted_label"
DEFAULT_MODELS_DIR = Path(__file__).resolve().parents[2] / "models"
HUMAN_REVIEW_DISCLAIMER = (
    "Advisory ML estimate for decision support only. Not an executive, revenue, "
    "or judicial determination. Requires human expert verification."
)


def train(input_csv: Path, models_dir: Path = DEFAULT_MODELS_DIR) -> dict:
    if not input_csv.exists():
        raise FileNotFoundError(
            f"Labeled Indore transition CSV not found at {input_csv}. "
            "Export real 2020->2025 Ag-to-BuiltUp transitions using "
            "backend/app/scripts/gee_indore_diversion_export.js and enrich via "
            "backend/app/scripts/enrich_diversion_features.py first."
        )

    df = pd.read_csv(input_csv)
    missing = [c for c in FEATURES + [TARGET] if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns in {input_csv}: {missing}")

    df = df.dropna(subset=FEATURES + [TARGET]).copy()
    if len(df) < 50:
        raise ValueError(f"Need at least 50 labeled rows to train reliably; found {len(df)}.")

    y = df[TARGET].astype(int)
    if y.nunique() < 2:
        raise ValueError(
            f"Target column '{TARGET}' must contain both classes (0 and 1); found {sorted(y.unique().tolist())}."
        )
    if int(y.value_counts().min()) < 5:
        raise ValueError(
            f"Each class in '{TARGET}' needs at least 5 rows for a stratified split; "
            f"counts={y.value_counts().to_dict()}."
        )

    X = df[FEATURES].astype(float)
    constant_features = [c for c in FEATURES if X[c].nunique(dropna=True) <= 1]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    clf = HistGradientBoostingClassifier(
        max_depth=4,
        learning_rate=0.05,
        max_iter=200,
        random_state=42,
    )
    clf.fit(X_train, y_train)

    probs = clf.predict_proba(X_test)[:, 1]
    roc_auc = round(float(roc_auc_score(y_test, probs)), 4)
    brier = round(float(brier_score_loss(y_test, probs)), 4)

    perm = permutation_importance(
        clf, X_test, y_test, scoring="roc_auc", n_repeats=10, random_state=42
    )
    importances = {
        feat: round(float(val), 4)
        for feat, val in sorted(
            zip(FEATURES, perm.importances_mean), key=lambda kv: kv[1], reverse=True
        )
    }

    circle_rate_note = (
        str(df["circle_rate_source"].iloc[0])
        if "circle_rate_source" in df.columns and len(df) > 0
        else "UNKNOWN"
    )
    rainfall_note = (
        str(df["rainfall_source"].iloc[0])
        if "rainfall_source" in df.columns and len(df) > 0
        else "UNKNOWN"
    )

    models_dir.mkdir(parents=True, exist_ok=True)
    model_path = models_dir / "diversion_ml_latest.joblib"
    card_path = models_dir / "diversion_ml_card.json"

    version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")
    joblib.dump(
        {"version": version, "model": clf, "features": FEATURES},
        model_path,
        compress=3,
    )
    card = {
        "model_name": "diversion_ml_latest",
        "model_type": "SUPERVISED_ML",
        "algorithm": "HistGradientBoostingClassifier",
        "version": version,
        "scope": "Indore District",
        "provenance": "REAL",
        "advisory_only": True,
        "source_csv": input_csv.name,
        "circle_rate_source": circle_rate_note,
        "rainfall_source": rainfall_note,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "row_count": int(len(df)),
        "train_count": int(len(X_train)),
        "test_count": int(len(X_test)),
        "class_counts": {str(k): int(v) for k, v in y.value_counts().sort_index().items()},
        "features": FEATURES,
        "constant_features": constant_features,
        "metrics": {
            "roc_auc": roc_auc,
            "brier_score": brier,
            "permutation_importance_roc_auc": importances,
        },
        "baseline_note": (
            "Complements deterministic Eq. 3.1 (Diversion Probability). "
            "DHI Eq. 3.2 (total 1.898 on parcels A, B, C) remains strictly deterministic "
            "until real labeled ULPIN-linked court-case outcomes are available."
        ),
        "human_review_disclaimer": HUMAN_REVIEW_DISCLAIMER,
    }
    card_path.write_text(json.dumps(card, indent=2), encoding="utf-8")
    print(f"Saved {model_path} and {card_path} (ROC-AUC={roc_auc}, Brier={brier}).")
    return card


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-csv", type=Path, required=True)
    parser.add_argument("--models-dir", type=Path, default=DEFAULT_MODELS_DIR)
    args = parser.parse_args()
    train(args.input_csv, args.models_dir)
