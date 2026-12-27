from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.deps import require_admin
from app.models.system import ApiIntegration, AuditLog
from app.models.user import User
from app.schemas.auth import (
    ApiIntegrationOut,
    AuditLogOut,
    UserAdminUpdate,
    UserApproveRequest,
    UserOut,
)

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=list[UserOut])
async def list_users(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[User]:
    result = await db.execute(select(User).order_by(User.created_at.asc()))
    return list(result.scalars().all())


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: UUID,
    payload: UserAdminUpdate,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> User:
    result = await db.execute(select(User).where(User.user_id == user_id))
    target = result.scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if target.user_id == admin.user_id and payload.is_admin is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admins cannot remove their own admin flag",
        )

    changes: dict[str, object] = {}
    if payload.role is not None and payload.role != target.role:
        changes["role"] = {"from": target.role, "to": payload.role}
        target.role = payload.role
    if payload.is_admin is not None and payload.is_admin != target.is_admin:
        changes["is_admin"] = {"from": target.is_admin, "to": payload.is_admin}
        target.is_admin = payload.is_admin
    if payload.is_active is not None and payload.is_active != target.is_active:
        changes["is_active"] = {"from": target.is_active, "to": payload.is_active}
        target.is_active = payload.is_active
    if payload.approval_status is not None and payload.approval_status != target.approval_status:
        changes["approval_status"] = {
            "from": target.approval_status,
            "to": payload.approval_status,
        }
        target.approval_status = payload.approval_status

    if changes:
        await log_audit(
            db,
            action="ADMIN_UPDATE_USER",
            user_id=admin.user_id,
            entity="users",
            entity_id=str(target.user_id),
            details=changes,
        )
        await db.commit()
        await db.refresh(target)

    return target


@router.post("/users/{user_id}/approve", response_model=UserOut)
async def approve_user(
    user_id: UUID,
    payload: UserApproveRequest | None = None,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> User:
    result = await db.execute(select(User).where(User.user_id == user_id))
    target = result.scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    assigned_role = (
        payload.role
        if payload is not None and payload.role is not None
        else (target.requested_role or target.role)
    )
    prev_status = target.approval_status
    prev_role = target.role
    target.approval_status = "APPROVED"
    target.is_active = True
    target.role = assigned_role

    await log_audit(
        db,
        action="ADMIN_APPROVE_USER",
        user_id=admin.user_id,
        entity="users",
        entity_id=str(target.user_id),
        details={
            "email": target.email,
            "approval_status": {"from": prev_status, "to": "APPROVED"},
            "role": {"from": prev_role, "to": assigned_role},
        },
    )
    await db.commit()
    await db.refresh(target)
    return target


@router.post("/users/{user_id}/reject", response_model=UserOut)
async def reject_user(
    user_id: UUID,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> User:
    result = await db.execute(select(User).where(User.user_id == user_id))
    target = result.scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    if target.user_id == admin.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admins cannot reject their own account",
        )

    prev_status = target.approval_status
    target.approval_status = "REJECTED"
    target.is_active = False

    await log_audit(
        db,
        action="ADMIN_REJECT_USER",
        user_id=admin.user_id,
        entity="users",
        entity_id=str(target.user_id),
        details={
            "email": target.email,
            "approval_status": {"from": prev_status, "to": "REJECTED"},
        },
    )
    await db.commit()
    await db.refresh(target)
    return target


@router.get("/audit-logs", response_model=list[AuditLogOut])
async def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    action: str | None = Query(default=None),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogOut]:
    stmt = (
        select(AuditLog, User.email)
        .outerjoin(User, User.user_id == AuditLog.user_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    )
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))

    rows = (await db.execute(stmt)).all()
    return [
        AuditLogOut(
            log_id=log.log_id,
            user_id=log.user_id,
            user_email=email,
            action=log.action,
            entity=log.entity,
            entity_id=log.entity_id,
            details=log.details or {},
            created_at=log.created_at,
        )
        for log, email in rows
    ]


@router.get("/integrations", response_model=list[ApiIntegrationOut])
async def list_integrations(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[ApiIntegration]:
    result = await db.execute(select(ApiIntegration).order_by(ApiIntegration.name.asc()))
    return list(result.scalars().all())
