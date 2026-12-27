"""CLI entrypoint to train and version the PARIVESH time-to-approval survival model.

Usage:
  python -m app.scripts.train_survival --csv-dir /tmp/parivesh_audit/parivesh_all
  python -m app.scripts.train_survival  # trains from PostgreSQL env_projects table
"""

import argparse
import json
from pathlib import Path

from app.services.survival_model import (
    DEFAULT_MODEL_DIR,
    train_survival_from_all_india_csvs,
    train_survival_model,
)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv-dir", type=str, default=None, help="Directory with all 36 Projects_*.csv files")
    parser.add_argument("--out-dir", type=str, default=str(DEFAULT_MODEL_DIR), help="Output directory for model artifacts")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    if args.csv_dir:
        card = train_survival_from_all_india_csvs(args.csv_dir, save_dir=out_dir)
    else:
        card = train_survival_model(save_dir=out_dir)

    print(json.dumps(
        {
            "version": card["version"],
            "n_total": card["n_total"],
            "n_train": card["n_train"],
            "n_test": card["n_test"],
            "metrics": {
                "cox_c_index": card["metrics"]["cox_c_index"],
                "baseline_km_c_index": card["metrics"]["baseline_km_c_index"],
                "state_km_c_index": card["metrics"]["state_km_c_index"],
                "beats_baseline": card["metrics"]["beats_baseline"],
                "beats_state_km_baseline": card["metrics"]["beats_state_km_baseline"],
                "calibration": card["metrics"]["calibration"],
                "model_comparison": card["metrics"]["model_comparison"],
                "mp_subset_metrics": card["metrics"]["mp_subset_metrics"],
            },
        },
        indent=2,
    ))
    print(f"Saved model artifacts to: {out_dir}")
