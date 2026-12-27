"""Phase F: Self-Service CSV/GeoJSON Analysis Tools (Auto-Profile, Filter, Group, Correlate, Trends, Export & Workspace Save)."""

import io
import json
import math
from typing import Any
from uuid import UUID

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User

router = APIRouter(prefix="/analysis-tools", tags=["analysis-tools"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
CAUSATION_WARNING = "Correlation does not imply causation. Always interpret statistical associations alongside domain evidence and sample size (n)."


def _safe_float(val: Any) -> float | None:
    try:
        v = float(val)
        return None if (math.isnan(v) or math.isinf(v)) else round(v, 4)
    except (TypeError, ValueError):
        return None


def _profile_dataframe(df: pd.DataFrame) -> dict[str, Any]:
    cols: list[dict[str, Any]] = []
    numeric_cols: list[str] = []
    categorical_cols: list[str] = []
    n_rows = int(len(df))

    for col in df.columns:
        s = df[col]
        missing = int(s.isna().sum())
        missing_pct = round(100.0 * missing / max(n_rows, 1), 1)
        unique_cnt = int(s.nunique(dropna=True))

        num_s = pd.to_numeric(s, errors="coerce")
        is_num = n_rows > 0 and num_s.notna().sum() >= max(1, int(0.8 * max(1, s.notna().sum())))
        if is_num:
            numeric_cols.append(str(col))
            cols.append(
                {
                    "name": str(col),
                    "type": "numeric",
                    "missing": missing,
                    "missing_pct": missing_pct,
                    "unique": unique_cnt,
                    "min": _safe_float(num_s.min()),
                    "max": _safe_float(num_s.max()),
                    "mean": _safe_float(num_s.mean()),
                    "median": _safe_float(num_s.median()),
                    "std": _safe_float(num_s.std()),
                }
            )
        else:
            categorical_cols.append(str(col))
            top_vals = [
                {"value": str(k)[:48], "count": int(v)}
                for k, v in s.dropna().astype(str).value_counts().head(5).items()
            ]
            cols.append(
                {
                    "name": str(col),
                    "type": "categorical",
                    "missing": missing,
                    "missing_pct": missing_pct,
                    "unique": unique_cnt,
                    "top_values": top_vals,
                }
            )

    return {
        "row_count": n_rows,
        "column_count": int(len(df.columns)),
        "numeric_columns": numeric_cols,
        "categorical_columns": categorical_cols,
        "columns": cols,
    }


def _extract_geojson_bbox(fc: dict[str, Any]) -> list[float] | None:
    xs: list[float] = []
    ys: list[float] = []

    def _walk(coords: Any) -> None:
        if isinstance(coords, (list, tuple)) and coords:
            if isinstance(coords[0], (int, float)) and len(coords) >= 2:
                xs.append(float(coords[0]))
                ys.append(float(coords[1]))
            else:
                for c in coords:
                    _walk(c)

    for feat in fc.get("features") or []:
        geom = feat.get("geometry") or {}
        _walk(geom.get("coordinates"))
    if not xs or not ys:
        return None
    return [round(min(xs), 6), round(min(ys), 6), round(max(xs), 6), round(max(ys), 6)]


@router.post("/profile")
async def profile_uploaded_file(
    file: UploadFile = File(...),
    _user: User = Depends(get_current_user),
):
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 10 MB limit.")

    fname = file.filename or "upload"
    lower = fname.lower()
    geojson_preview = None
    bbox = None

    try:
        if lower.endswith(".geojson") or lower.endswith(".json"):
            payload = json.loads(raw.decode("utf-8-sig"))
            if payload.get("type") == "FeatureCollection":
                fc = payload
            elif payload.get("type") == "Feature":
                fc = {"type": "FeatureCollection", "features": [payload]}
            else:
                raise ValueError("GeoJSON must be a Feature or FeatureCollection.")
            rows = [dict(f.get("properties") or {}) for f in (fc.get("features") or [])]
            df = pd.DataFrame(rows)
            file_format = "GEOJSON"
            bbox = _extract_geojson_bbox(fc)
            geojson_preview = {"type": "FeatureCollection", "features": (fc.get("features") or [])[:300]}
        elif lower.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(raw))
            file_format = "CSV"
        else:
            raise HTTPException(status_code=400, detail="Only .csv, .geojson, or .json files are supported.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Failed to parse file: {exc}")

    profile = _profile_dataframe(df)
    if bbox:
        profile["bbox"] = bbox

    sample_df = df.head(500).replace({np.nan: None})
    sample_rows = json.loads(sample_df.to_json(orient="records", date_format="iso"))

    return {
        "filename": fname,
        "file_format": file_format,
        "profile": profile,
        "sample_rows": sample_rows,
        "geojson": geojson_preview,
        "causation_warning": CAUSATION_WARNING,
    }


class CorrelateRequest(BaseModel):
    rows: list[dict[str, Any]] = Field(..., min_length=3)
    x_col: str
    y_col: str


@router.post("/correlate")
async def correlate_columns(
    payload: CorrelateRequest,
    _user: User = Depends(get_current_user),
):
    df = pd.DataFrame(payload.rows)
    if payload.x_col not in df.columns or payload.y_col not in df.columns:
        raise HTTPException(status_code=400, detail="Requested columns not found in dataset.")

    pair = pd.DataFrame(
        {
            "x": pd.to_numeric(df[payload.x_col], errors="coerce"),
            "y": pd.to_numeric(df[payload.y_col], errors="coerce"),
        }
    ).dropna()
    n = int(len(pair))
    if n < 3:
        raise HTTPException(status_code=400, detail=f"Need at least 3 paired numeric observations (found n={n}).")

    pearson = _safe_float(pair["x"].corr(pair["y"], method="pearson"))
    spearman = _safe_float(pair["x"].corr(pair["y"], method="spearman"))

    return {
        "x_col": payload.x_col,
        "y_col": payload.y_col,
        "sample_size_n": n,
        "pearson_r": pearson,
        "spearman_rho": spearman,
        "warning": CAUSATION_WARNING,
    }


class GroupRequest(BaseModel):
    rows: list[dict[str, Any]] = Field(..., min_length=1)
    group_by: str
    metric_col: str | None = None
    agg: str = Field(default="mean", pattern="^(count|sum|mean|median)$")
    filter_col: str | None = None
    filter_val: str | None = None


@router.post("/group")
async def group_and_aggregate(
    payload: GroupRequest,
    _user: User = Depends(get_current_user),
):
    df = pd.DataFrame(payload.rows)
    if payload.group_by not in df.columns:
        raise HTTPException(status_code=400, detail="group_by column not found.")
    if payload.filter_col and payload.filter_col in df.columns and payload.filter_val:
        df = df[df[payload.filter_col].astype(str).str.lower().str.contains(payload.filter_val.strip().lower(), na=False)]
    if df.empty:
        return {"groups": [], "total_rows_after_filter": 0}

    grouped = df.groupby(df[payload.group_by].fillna("(missing)").astype(str))
    out: list[dict[str, Any]] = []
    if payload.agg == "count" or not payload.metric_col or payload.metric_col not in df.columns:
        for k, g in grouped:
            out.append({"group": str(k)[:60], "value": int(len(g)), "n": int(len(g))})
    else:
        for k, g in grouped:
            vals = pd.to_numeric(g[payload.metric_col], errors="coerce").dropna()
            if vals.empty:
                continue
            v = getattr(vals, payload.agg)()
            out.append({"group": str(k)[:60], "value": _safe_float(v), "n": int(len(vals))})

    out.sort(key=lambda r: (r["value"] is None, -(r["value"] or 0)))
    return {
        "group_by": payload.group_by,
        "metric_col": payload.metric_col,
        "agg": payload.agg,
        "total_rows_after_filter": int(len(df)),
        "groups": out[:25],
    }


class SaveAnalysisRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    workspace_id: UUID | None = None
    source_filename: str = Field(..., max_length=255)
    file_format: str = Field(..., pattern="^(CSV|GEOJSON)$")
    profile: dict[str, Any]
    config: dict[str, Any] = Field(default_factory=dict)
    summary_result: dict[str, Any] = Field(default_factory=dict)


@router.post("/save", status_code=status.HTTP_201_CREATED)
async def save_analysis(
    payload: SaveAnalysisRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.workspace_id is not None:
        member = (
            await db.execute(
                text(
                    "SELECT 1 FROM workspace_members WHERE workspace_id = CAST(:w AS uuid) AND user_id = CAST(:u AS uuid)"
                ),
                {"w": str(payload.workspace_id), "u": str(current_user.user_id)},
            )
        ).scalar()
        if not member and not current_user.is_admin:
            raise HTTPException(status_code=403, detail="You are not a member of that workspace.")

    row = (
        await db.execute(
            text(
                """
                INSERT INTO saved_analyses
                    (workspace_id, owner_id, name, source_filename, file_format, profile, config, summary_result)
                VALUES
                    (CAST(:w AS uuid), CAST(:u AS uuid), :n, :fn, :fmt, CAST(:p AS jsonb), CAST(:c AS jsonb), CAST(:s AS jsonb))
                RETURNING analysis_id::text AS analysis_id, name, file_format, created_at
                """
            ),
            {
                "w": str(payload.workspace_id) if payload.workspace_id else None,
                "u": str(current_user.user_id),
                "n": payload.name.strip(),
                "fn": payload.source_filename,
                "fmt": payload.file_format,
                "p": json.dumps(payload.profile),
                "c": json.dumps(payload.config),
                "s": json.dumps(payload.summary_result),
            },
        )
    ).mappings().first()

    await log_audit(
        db,
        action="ANALYSIS_SAVE",
        user_id=current_user.user_id,
        entity="saved_analyses",
        entity_id=row["analysis_id"],
        details={"name": payload.name, "workspace_id": str(payload.workspace_id) if payload.workspace_id else None},
    )
    await db.commit()
    return {**dict(row), "created_at": row["created_at"].isoformat()}


@router.get("/saved")
async def list_saved_analyses(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        await db.execute(
            text(
                """
                SELECT a.analysis_id::text AS analysis_id, a.workspace_id::text AS workspace_id,
                       a.name, a.source_filename, a.file_format, a.profile, a.summary_result, a.created_at
                FROM saved_analyses a
                LEFT JOIN workspace_members wm
                  ON wm.workspace_id = a.workspace_id AND wm.user_id = CAST(:u AS uuid)
                WHERE a.owner_id = CAST(:u AS uuid) OR wm.user_id IS NOT NULL
                ORDER BY a.created_at DESC
                LIMIT 50
                """
            ),
            {"u": str(current_user.user_id)},
        )
    ).mappings().all()

    return {
        "analyses": [
            {**dict(r), "created_at": r["created_at"].isoformat()}
            for r in rows
        ]
    }
