from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import text

from app.core.database import SyncSessionLocal
from app.services.dhi import compute_dhi
from app.services.diversion import compute_diversion
from workers.celery_app import celery_app


@celery_app.task(name="workers.tasks.run_simulation_task")
def run_simulation_task(run_id_str: str) -> dict[str, str]:
    run_id = UUID(run_id_str)
    with SyncSessionLocal() as db:
        run_row = db.execute(
            text(
                """
                SELECT run_id, model, parameters
                FROM simulation_runs
                WHERE run_id = :run_id
                """
            ),
            {"run_id": run_id},
        ).mappings().one_or_none()

        if run_row is None:
            return {"run_id": run_id_str, "status": "NOT_FOUND"}

        db.execute(
            text(
                """
                UPDATE simulation_runs
                SET status = 'RUNNING'
                WHERE run_id = :run_id
                """
            ),
            {"run_id": run_id},
        )
        db.commit()

        try:
            model = run_row["model"]
            params = run_row["parameters"] or {}

            parcel_rows = db.execute(
                text(
                    """
                    SELECT
                        p.ulpin,
                        p.area_hectares,
                        p.owner_count,
                        p.cadastral_verified,
                        p.ndvi_degradation,
                        p.dist_infra_km,
                        p.circle_rate_var_pct,
                        p.canal_irrigation,
                        COUNT(c.case_id) FILTER (WHERE c.status = 'PENDING') AS pending_cases
                    FROM run_parcels rp
                    JOIN land_parcels p ON p.parcel_id = rp.parcel_id
                    LEFT JOIN court_cases c ON c.parcel_id = p.parcel_id
                    WHERE rp.run_id = :run_id
                    GROUP BY p.parcel_id
                    ORDER BY p.ulpin ASC
                    """
                ),
                {"run_id": run_id},
            ).mappings().all()

            parcels_data = [dict(r) for r in parcel_rows]

            # Resolve real Indore khasra ULPINs from cadastral_fields when present
            real_ulpins = list(dict.fromkeys(params.get("real_field_ulpins") or []))
            if not real_ulpins and params.get("parcel_ulpins"):
                seen_u = {str(p["ulpin"]) for p in parcels_data}
                real_ulpins = [str(u) for u in params["parcel_ulpins"] if str(u) not in seen_u]

            if real_ulpins:
                has_cf = bool(
                    db.execute(text("SELECT to_regclass('public.cadastral_fields') IS NOT NULL")).scalar()
                )
                if has_cf:
                    has_fcc = bool(
                        db.execute(text("SELECT to_regclass('public.field_court_cases') IS NOT NULL")).scalar()
                    )
                    cf_rows = db.execute(
                        text(
                            """
                            SELECT ulpin, area_ha, pressure, building_share_2023
                            FROM cadastral_fields
                            WHERE ulpin = ANY(:u)
                            ORDER BY ulpin ASC
                            """
                        ),
                        {"u": real_ulpins},
                    ).mappings().all()
                    pending_map: dict[str, int] = {}
                    if has_fcc and cf_rows:
                        cr = db.execute(
                            text(
                                """
                                SELECT ulpin, COUNT(*) AS cnt
                                FROM field_court_cases
                                WHERE ulpin = ANY(:u) AND UPPER(status) = 'PENDING'
                                GROUP BY ulpin
                                """
                            ),
                            {"u": [str(r["ulpin"]) for r in cf_rows]},
                        ).mappings().all()
                        pending_map = {str(r["ulpin"]): int(r["cnt"] or 0) for r in cr}
                    for r in cf_rows:
                        u = str(r["ulpin"])
                        parcels_data.append(
                            {
                                "ulpin": u,
                                "area_hectares": float(r["area_ha"] or 0.0),
                                "owner_count": 0,  # Zero PII stored in research copy
                                "cadastral_verified": True,
                                "ndvi_degradation": None,
                                "dist_infra_km": None,
                                "circle_rate_var_pct": None,
                                "canal_irrigation": None,
                                "pending_cases": pending_map.get(u, 0),
                            }
                        )

            if model == "DIVERSION":
                result_payload = compute_diversion(
                    parcels=parcels_data,
                    coefficients=params.get("coefficients"),
                )
            elif model == "DHI":
                result_payload = compute_dhi(
                    parcels=parcels_data,
                    weights=params.get("weights"),
                )
            else:
                raise ValueError(f"Unsupported simulation model: {model}")

            db.execute(
                text(
                    """
                    UPDATE simulation_runs
                    SET status = 'SUCCEEDED',
                        result = CAST(:result AS jsonb),
                        error = NULL,
                        finished_at = :finished_at
                    WHERE run_id = :run_id
                    """
                ),
                {
                    "run_id": run_id,
                    "result": __import__("json").dumps(result_payload),
                    "finished_at": datetime.now(timezone.utc),
                },
            )
            db.commit()
            return {"run_id": run_id_str, "status": "SUCCEEDED"}

        except Exception as exc:
            db.rollback()
            db.execute(
                text(
                    """
                    UPDATE simulation_runs
                    SET status = 'FAILED',
                        error = :error,
                        finished_at = :finished_at
                    WHERE run_id = :run_id
                    """
                ),
                {
                    "run_id": run_id,
                    "error": str(exc),
                    "finished_at": datetime.now(timezone.utc),
                },
            )
            db.commit()
            return {"run_id": run_id_str, "status": "FAILED"}
