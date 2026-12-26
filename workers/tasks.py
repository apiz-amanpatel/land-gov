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
