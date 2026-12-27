from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User

router = APIRouter(prefix="/workspaces", tags=["workspace-comments"])


class WorkspaceCommentCreate(BaseModel):
    body: str = Field(..., min_length=1, max_length=2000)
    ulpin: str | None = Field(default=None, max_length=14)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)


async def _ensure_member(db: AsyncSession, workspace_id: UUID, user_id: UUID) -> None:
    member = (
        await db.execute(
            text(
                """
                SELECT 1 FROM workspace_members
                WHERE workspace_id = :wid AND user_id = :uid
                """
            ),
            {"wid": workspace_id, "uid": user_id},
        )
    ).scalar_one_or_none()
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not a member of this workspace",
        )


@router.get("/{workspace_id}/comments")
async def list_workspace_comments(
    workspace_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await _ensure_member(db, workspace_id, current_user.user_id)
    rows = (
        await db.execute(
            text(
                """
                SELECT
                    c.comment_id,
                    c.body,
                    c.ulpin,
                    ST_X(c.location) AS lon,
                    ST_Y(c.location) AS lat,
                    c.created_at,
                    u.full_name AS author_name,
                    u.role AS author_role
                FROM workspace_comments c
                JOIN users u ON u.user_id = c.user_id
                WHERE c.workspace_id = :wid
                ORDER BY c.created_at DESC
                LIMIT 100
                """
            ),
            {"wid": workspace_id},
        )
    ).mappings().all()
    return [
        {
            "comment_id": str(r["comment_id"]),
            "body": r["body"],
            "ulpin": r["ulpin"],
            "lon": float(r["lon"]) if r["lon"] is not None else None,
            "lat": float(r["lat"]) if r["lat"] is not None else None,
            "author_name": r["author_name"],
            "author_role": r["author_role"],
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


@router.post("/{workspace_id}/comments", status_code=status.HTTP_201_CREATED)
async def create_workspace_comment(
    workspace_id: UUID,
    payload: WorkspaceCommentCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await _ensure_member(db, workspace_id, current_user.user_id)
    if payload.lon is not None and payload.lat is not None:
        row = (
            await db.execute(
                text(
                    """
                    INSERT INTO workspace_comments (workspace_id, user_id, body, ulpin, location)
                    VALUES (:wid, :uid, :body, :ulpin, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))
                    RETURNING comment_id, created_at
                    """
                ),
                {
                    "wid": workspace_id,
                    "uid": current_user.user_id,
                    "body": payload.body,
                    "ulpin": payload.ulpin,
                    "lon": payload.lon,
                    "lat": payload.lat,
                },
            )
        ).mappings().one()
    else:
        row = (
            await db.execute(
                text(
                    """
                    INSERT INTO workspace_comments (workspace_id, user_id, body, ulpin)
                    VALUES (:wid, :uid, :body, :ulpin)
                    RETURNING comment_id, created_at
                    """
                ),
                {
                    "wid": workspace_id,
                    "uid": current_user.user_id,
                    "body": payload.body,
                    "ulpin": payload.ulpin,
                },
            )
        ).mappings().one()
    await db.commit()
    return {
        "comment_id": str(row["comment_id"]),
        "body": payload.body,
        "ulpin": payload.ulpin,
        "lon": payload.lon,
        "lat": payload.lat,
        "author_name": current_user.full_name,
        "author_role": current_user.role,
        "created_at": row["created_at"].isoformat(),
    }
