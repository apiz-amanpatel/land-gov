import math
from typing import Any

DISCLAIMER = (
    "Advisory estimate for decision support. "
    "Not an executive or judicial determination."
)

DEFAULT_COEFFICIENTS: dict[str, float] = {
    "b0": -2.0,
    "b1": 3.0,
    "b2": 2.0,
    "b3": 0.02,
    "b4": 1.5,
}


def compute_diversion_for_parcel(
    ulpin: str,
    ndvi_degradation: float | None,
    dist_infra_km: float | None,
    circle_rate_var_pct: float | None,
    canal_irrigation: float | None,
    coefficients: dict[str, float] | None = None,
) -> dict[str, Any]:
    missing: list[str] = []
    if ndvi_degradation is None:
        missing.append("ndvi_degradation")
    if dist_infra_km is None:
        missing.append("dist_infra_km")
    if circle_rate_var_pct is None:
        missing.append("circle_rate_var_pct")
    if canal_irrigation is None:
        missing.append("canal_irrigation")

    if missing:
        return {
            "ulpin": ulpin,
            "status": "missing_data",
            "missing_fields": missing,
            "probability": None,
            "terms": None,
        }

    c = {**DEFAULT_COEFFICIENTS, **(coefficients or {})}
    b0 = float(c["b0"])
    b1 = float(c["b1"])
    b2 = float(c["b2"])
    b3 = float(c["b3"])
    b4 = float(c["b4"])

    ndvi_term = b1 * float(ndvi_degradation)
    proximity_term = b2 / max(float(dist_infra_km), 0.1)
    circle_rate_term = b3 * float(circle_rate_var_pct)
    irrigation_term = -b4 * float(canal_irrigation)

    z = b0 + ndvi_term + proximity_term + circle_rate_term + irrigation_term
    if z >= 0:
        prob = 1.0 / (1.0 + math.exp(-z))
    else:
        exp_z = math.exp(z)
        prob = exp_z / (1.0 + exp_z)

    return {
        "ulpin": ulpin,
        "probability": round(prob, 4),
        "terms": {
            "intercept": round(b0, 4),
            "ndvi": round(ndvi_term, 4),
            "proximity": round(proximity_term, 4),
            "circle_rate": round(circle_rate_term, 4),
            "irrigation": round(irrigation_term, 4),
        },
    }


def compute_diversion(
    parcels: list[dict[str, Any]],
    coefficients: dict[str, float] | None = None,
) -> dict[str, Any]:
    results = [
        compute_diversion_for_parcel(
            ulpin=str(p["ulpin"]),
            ndvi_degradation=p.get("ndvi_degradation"),
            dist_infra_km=p.get("dist_infra_km"),
            circle_rate_var_pct=p.get("circle_rate_var_pct"),
            canal_irrigation=p.get("canal_irrigation"),
            coefficients=coefficients,
        )
        for p in parcels
    ]
    return {
        "parcels": results,
        "disclaimer": DISCLAIMER,
    }
