import base64
import io
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.deps import get_current_user
from app.models.user import User

router = APIRouter(prefix="/reports", tags=["reports"])

DISPUTE_VISIBLE_ROLES = {"POLICYMAKER", "GOVT_OFFICIAL", "RESEARCHER", "INSTITUTE"}

ADVISORY_DISCLAIMER = (
    "Advisory Disclaimer: All scores, projections, and indices in this report are "
    "empirical prototype estimations using mock data to support evidence-based policy "
    "evaluation. They do not constitute executive or judicial determinations and "
    "require human-in-the-loop expert verification."
)


class PdfReportRequest(BaseModel):
    title: str = Field(default="Land Governance Policy Simulation Report", max_length=200)
    model: str = Field(default="DHI", max_length=64)
    assumptions: dict[str, Any] = Field(default_factory=dict)
    results: dict[str, Any] = Field(default_factory=dict)
    map_snapshot_base64: str | None = Field(
        default=None, description="Optional data:image/png;base64,... map snapshot"
    )


def _sanitize_results_for_role(results: dict[str, Any], role: str) -> dict[str, Any]:
    if role in DISPUTE_VISIBLE_ROLES:
        return results
    # Strip dispute/litigation fields for PUBLIC / INDUSTRY_EXPERT
    clean = {}
    for k, v in results.items():
        if any(word in k.lower() for word in ("dispute", "litigation", "case", "dhi")):
            clean[k] = "Masked for role"
        else:
            clean[k] = v
    return clean


@router.post("/pdf")
async def generate_pdf_report(
    payload: PdfReportRequest,
    current_user: User = Depends(get_current_user),
) -> Response:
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

    story.append(Paragraph(payload.title, styles["Title"]))
    story.append(
        Paragraph(
            f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | "
            f"User: {current_user.full_name} ({current_user.role}) | Model: {payload.model}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 0.4 * cm))

    # Optional map snapshot
    if payload.map_snapshot_base64:
        try:
            raw_b64 = payload.map_snapshot_base64.split(",", 1)[-1]
            img_bytes = base64.b64decode(raw_b64)
            img = RLImage(io.BytesIO(img_bytes), width=15 * cm, height=8.5 * cm)
            story.append(Paragraph("Map Snapshot", styles["Heading2"]))
            story.append(img)
            story.append(Spacer(1, 0.4 * cm))
        except Exception:
            story.append(Paragraph("Map snapshot could not be decoded.", styles["Italic"]))

    # Assumptions table
    story.append(Paragraph("Assumptions & Input Parameters", styles["Heading2"]))
    if payload.assumptions:
        a_rows = [["Parameter", "Value"]] + [
            [str(k), str(v)[:120]] for k, v in payload.assumptions.items()
        ]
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
        story.append(Paragraph("No explicit assumptions provided.", styles["Normal"]))
    story.append(Spacer(1, 0.4 * cm))

    # Results table (role-masked)
    story.append(Paragraph("Simulation Results", styles["Heading2"]))
    safe_results = _sanitize_results_for_role(payload.results, current_user.role)
    if safe_results:
        r_rows = [["Metric", "Value"]] + [
            [str(k), str(v)[:140]] for k, v in safe_results.items()
        ]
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
        story.append(Paragraph("No results attached.", styles["Normal"]))
    story.append(Spacer(1, 0.6 * cm))

    story.append(Paragraph(ADVISORY_DISCLAIMER, styles["Italic"]))
    doc.build(story)

    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=landgov_report.pdf"},
    )
