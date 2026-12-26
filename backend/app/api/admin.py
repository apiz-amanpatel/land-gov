from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.deps import require_admin
from app.models.system import ApiIntegration
from app.models.user import User
from app.schemas.auth import ApiIntegrationOut, UserAdminUpdate, UserOut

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


@router.get("/integrations", response_model=list[ApiIntegrationOut])
async def list_integrations(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[ApiIntegration]:
    result = await db.execute(select(ApiIntegration).order_by(ApiIntegration.name.asc()))
    return list(result.scalars().all())
