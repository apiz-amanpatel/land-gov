"""Phase A: PDF Reports built strictly from saved simulation_runs in PostgreSQL."""

import base64
import io
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.simulation import SimulationRun
from app.models.user import User

router = APIRouter(prefix="/reports", tags=["reports"])

DISPUTE_VISIBLE_ROLES = {"POLICYMAKER", "GOVT_OFFICIAL", "RESEARCHER", "INSTITUTE"}

ADVISORY_DISCLAIMER = (
    "NOT A CERTIFIED COPY — Academic prototype display only. Obtain official certified "
    "Khasra / B-1 copies from MP Bhulekh (webgis2.mpbhulekh.gov.in), IGRMP (www.mpigr.gov.in), "
    "eCourts India (services.ecourts.gov.in/ecourtindia_v6/), or MP RCCMS (rcms.mp.gov.in). "
    "All scores, projections, and indices in this report are loaded from saved database "
    "simulation runs to support evidence-based policy evaluation and require human-in-the-loop "
    "expert verification."
)


class PdfReportRequest(BaseModel):
    """Strictly forbids client-supplied results or assumptions — DB run_id only."""

    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    title: str | None = Field(default=None, max_length=200)
    map_snapshot_base64: str | None = Field(
        default=None, description="Optional data:image/png;base64,... map snapshot"
    )


def _sanitize_results_for_role(results: dict[str, Any], role: str) -> dict[str, Any]:
    if role in DISPUTE_VISIBLE_ROLES:
        return results
    clean: dict[str, Any] = {}
    for k, v in results.items():
        if any(word in k.lower() for word in ("dispute", "litigation", "case", "dhi")):
            clean[k] = "hidden for your role"
        elif isinstance(v, list):
            clean[k] = f"{len(v)} items (sensitive litigation fields hidden for your role)"
        else:
            clean[k] = v
    return clean


def _render_run_pdf(
    run: SimulationRun,
    current_user: User,
    title: str | None = None,
    map_snapshot_base64: str | None = None,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )
    styles = getSampleStyleSheet()
    story: list[Any] = []

    report_title = title or f"Land Governance {run.model} Simulation Report"
    story.append(Paragraph(report_title, styles["Title"]))
    story.append(
        Paragraph(
            f"Run ID: {run.run_id} | Status: {run.status} | Model: {run.model} (Rule-based, NOT trained ML)",
            styles["Normal"],
        )
    )
    story.append(
        Paragraph(
            f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | "
            f"Requested by: {current_user.full_name} ({current_user.role}) | "
            f"Run Created: {run.created_at.strftime('%Y-%m-%d %H:%M UTC')}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 0.3 * cm))
    story.append(
        Paragraph(
            "<b>DATA SOURCE:</b> Saved PostgreSQL <code>simulation_runs</code> record (not client-supplied). "
            "<b>PROVENANCE:</b> DEMO / Academic Prototype.",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 0.4 * cm))

    if map_snapshot_base64:
        try:
            raw_b64 = map_snapshot_base64.split(",", 1)[-1]
            img_bytes = base64.b64decode(raw_b64)
            img = RLImage(io.BytesIO(img_bytes), width=15 * cm, height=8.5 * cm)
            story.append(Paragraph("Map Snapshot", styles["Heading2"]))
            story.append(img)
            story.append(Spacer(1, 0.4 * cm))
        except Exception:
            story.append(Paragraph("Map snapshot could not be decoded.", styles["Italic"]))

    params = run.parameters if isinstance(run.parameters, dict) else {}
    story.append(Paragraph("Saved Input Parameters (from Database)", styles["Heading2"]))
    if params:
        a_rows = [["Parameter", "Value"]] + [[str(k), str(v)[:140]] for k, v in params.items()]
        a_tbl = Table(a_rows, colWidths=[6 * cm, 11 * cm])
        a_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(a_tbl)
    else:
        story.append(Paragraph("No parameters recorded.", styles["Normal"]))
    story.append(Spacer(1, 0.4 * cm))

    raw_results = run.result if isinstance(run.result, dict) else {}
    story.append(Paragraph("Saved Simulation Results (Role-Masked)", styles["Heading2"]))
    safe_results = _sanitize_results_for_role(raw_results, current_user.role)
    if safe_results:
        if current_user.role not in DISPUTE_VISIBLE_ROLES and run.model == "DHI":
            safe_results = {
                "dhi_status": "hidden for your role",
                "note": "Dispute Hazard Index values depend on restricted litigation records.",
            }
        r_rows = [["Metric", "Value"]] + [[str(k), str(v)[:140]] for k, v in safe_results.items()]
        r_tbl = Table(r_rows, colWidths=[6 * cm, 11 * cm])
        r_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(r_tbl)
    else:
        story.append(Paragraph("No results stored for this run.", styles["Normal"]))
    story.append(Spacer(1, 0.6 * cm))

    story.append(Paragraph(ADVISORY_DISCLAIMER, styles["Italic"]))
    doc.build(story)
    return buf.getvalue()


async def _load_authorized_run(
    run_id: UUID, current_user: User, db: AsyncSession
) -> SimulationRun:
    res = await db.execute(select(SimulationRun).where(SimulationRun.run_id == run_id))
    run = res.scalar_one_or_none()
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Simulation run '{run_id}' not found.",
        )
    if (
        run.user_id != current_user.user_id
        and not current_user.is_admin
        and current_user.role not in DISPUTE_VISIBLE_ROLES
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not permitted to export this simulation run.",
        )
    return run


@router.post("/pdf")
async def generate_pdf_report(
    payload: PdfReportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    run = await _load_authorized_run(payload.run_id, current_user, db)
    pdf_bytes = _render_run_pdf(
        run=run,
        current_user=current_user,
        title=payload.title,
        map_snapshot_base64=payload.map_snapshot_base64,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="landgov_run_{str(run.run_id)[:8]}.pdf"'
        },
    )


@router.get("/runs/{run_id}.pdf")
async def download_saved_run_pdf(
    run_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    run = await _load_authorized_run(run_id, current_user, db)
    pdf_bytes = _render_run_pdf(run=run, current_user=current_user)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="landgov_run_{str(run.run_id)[:8]}.pdf"'
        },
    )
