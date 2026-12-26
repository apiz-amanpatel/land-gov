import math
from typing import Any

DISCLAIMER = (
    "Advisory estimate for decision support. "
    "Not an executive or judicial determination."
)

DEFAULT_WEIGHTS: dict[str, float] = {
    "w1": 0.5,
    "w2": 0.3,
    "w3": 0.2,
}


def validate_dhi_weights(weights: dict[str, float]) -> tuple[float, float, float]:
    w1 = float(weights["w1"])
    w2 = float(weights["w2"])
    w3 = float(weights["w3"])
    if w1 < 0 or w2 < 0 or w3 < 0:
        raise ValueError("DHI weights must be non-negative")
    if abs((w1 + w2 + w3) - 1.0) > 1e-6:
        raise ValueError("DHI weights w1 + w2 + w3 must sum to 1.0")
    return w1, w2, w3


def compute_dhi(
    parcels: list[dict[str, Any]],
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    w1, w2, w3 = validate_dhi_weights(w)

    parcel_results: list[dict[str, Any]] = []
    rounded_scores: list[float] = []

    for p in parcels:
        area = float(p["area_hectares"])
        if area <= 0:
            raise ValueError(f"Parcel {p['ulpin']} has non-positive area_hectares")
        pending = int(p["pending_cases"])
        verified = bool(p["cadastral_verified"])
        owners = int(p["owner_count"])

        litigation = w1 * (pending / area)
        unverified = w2 * (0.0 if verified else 1.0)
        fragmentation = w3 * math.log(1.0 + owners)

        score = round(litigation + unverified + fragmentation, 3)
        rounded_scores.append(score)

        parcel_results.append(
            {
                "ulpin": str(p["ulpin"]),
                "score": score,
                "factors": {
                    "litigation": round(litigation, 3),
                    "unverified": round(unverified, 3),
                    "fragmentation": round(fragmentation, 3),
                },
            }
        )

    total = round(sum(rounded_scores), 3)
    mean_per_parcel = round(total / len(rounded_scores), 3) if rounded_scores else 0.0

    return {
        "total": total,
        "mean_per_parcel": mean_per_parcel,
        "parcels": parcel_results,
        "disclaimer": DISCLAIMER,
    }
