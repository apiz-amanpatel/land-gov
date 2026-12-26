from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.deps import get_current_user, require_roles
from app.models.document import Dataset, Document
from app.models.simulation import SimulationRun
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceResource
from app.schemas.workspace import (
    WorkspaceCreate,
    WorkspaceDetailOut,
    WorkspaceMemberCreate,
    WorkspaceMemberOut,
    WorkspaceOut,
    WorkspaceResourceCreate,
    WorkspaceResourceOut,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])

WORKSPACE_CREATE_ROLES = ("RESEARCHER", "POLICYMAKER", "GOVT_OFFICIAL", "INSTITUTE")


async def _get_membership(
    db: AsyncSession, workspace_id: UUID, user_id: UUID
) -> WorkspaceMember:
    res = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    member = res.scalar_one_or_none()
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found",
        )
    return member


@router.get("", response_model=list[WorkspaceOut])
async def list_workspaces(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Workspace]:
    stmt = (
        select(Workspace)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.workspace_id)
        .where(WorkspaceMember.user_id == current_user.user_id)
        .order_by(Workspace.created_at.desc())
    )
    res = await db.execute(stmt)
    return list(res.scalars().all())


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: WorkspaceCreate,
    current_user: User = Depends(require_roles(*WORKSPACE_CREATE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> Workspace:
    ws = Workspace(
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        owner_id=current_user.user_id,
    )
    db.add(ws)
    await db.flush()

    db.add(
        WorkspaceMember(
            workspace_id=ws.workspace_id,
            user_id=current_user.user_id,
            member_role="OWNER",
        )
    )
    await log_audit(
        db,
        action="WORKSPACE_CREATE",
        user_id=current_user.user_id,
        entity="workspaces",
        entity_id=str(ws.workspace_id),
        details={"name": ws.name},
    )
    await db.commit()
    await db.refresh(ws)
    return ws


@router.get("/{workspace_id}", response_model=WorkspaceDetailOut)
async def get_workspace(
    workspace_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceDetailOut:
    await _get_membership(db, workspace_id, current_user.user_id)

    ws_res = await db.execute(
        select(Workspace).where(Workspace.workspace_id == workspace_id)
    )
    ws = ws_res.scalar_one_or_none()
    if ws is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found",
        )

    members_res = await db.execute(
        select(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id)
    )
    resources_res = await db.execute(
        select(WorkspaceResource).where(WorkspaceResource.workspace_id == workspace_id)
    )

    return WorkspaceDetailOut(
        workspace_id=ws.workspace_id,
        name=ws.name,
        description=ws.description,
        owner_id=ws.owner_id,
        created_at=ws.created_at,
        members=list(members_res.scalars().all()),
        resources=list(resources_res.scalars().all()),
    )


@router.post(
    "/{workspace_id}/members",
    response_model=WorkspaceMemberOut,
    status_code=status.HTTP_201_CREATED,
)
async def upsert_member(
    workspace_id: UUID,
    payload: WorkspaceMemberCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceMember:
    actor = await _get_membership(db, workspace_id, current_user.user_id)
    if actor.member_role != "OWNER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only workspace OWNER can manage members",
        )

    target_user = (
        await db.execute(select(User).where(User.user_id == payload.user_id))
    ).scalar_one_or_none()
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target user not found",
        )

    existing = (
        await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == payload.user_id,
            )
        )
    ).scalar_one_or_none()

    if existing is not None:
        if existing.member_role == "OWNER" and payload.member_role != "OWNER":
            owner_count = int(
                (
                    await db.execute(
                        select(func.count(WorkspaceMember.user_id)).where(
                            WorkspaceMember.workspace_id == workspace_id,
                            WorkspaceMember.member_role == "OWNER",
                        )
                    )
                ).scalar_one()
            )
            if owner_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot demote the last OWNER of a workspace",
                )
        existing.member_role = payload.member_role
        member = existing
    else:
        member = WorkspaceMember(
            workspace_id=workspace_id,
            user_id=payload.user_id,
            member_role=payload.member_role,
        )
        db.add(member)

    await log_audit(
        db,
        action="WORKSPACE_MEMBER_UPSERT",
        user_id=current_user.user_id,
        entity="workspace_members",
        entity_id=f"{workspace_id}:{payload.user_id}",
        details={"member_role": payload.member_role},
    )
    await db.commit()
    await db.refresh(member)
    return member


@router.delete(
    "/{workspace_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_member(
    workspace_id: UUID,
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    actor = await _get_membership(db, workspace_id, current_user.user_id)
    if actor.member_role != "OWNER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only workspace OWNER can remove members",
        )

    target = (
        await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found",
        )

    if target.member_role == "OWNER":
        owner_count = int(
            (
                await db.execute(
                    select(func.count(WorkspaceMember.user_id)).where(
                        WorkspaceMember.workspace_id == workspace_id,
                        WorkspaceMember.member_role == "OWNER",
                    )
                )
            ).scalar_one()
        )
        if owner_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot remove the last OWNER of a workspace",
            )

    await db.delete(target)
    await log_audit(
        db,
        action="WORKSPACE_MEMBER_REMOVE",
        user_id=current_user.user_id,
        entity="workspace_members",
        entity_id=f"{workspace_id}:{user_id}",
    )
    await db.commit()


@router.post(
    "/{workspace_id}/resources",
    response_model=WorkspaceResourceOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_resource(
    workspace_id: UUID,
    payload: WorkspaceResourceCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResource:
    actor = await _get_membership(db, workspace_id, current_user.user_id)
    if actor.member_role not in ("OWNER", "EDITOR"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only OWNER or EDITOR can add resources",
        )

    if payload.resource_type == "DOCUMENT":
        doc = (
            await db.execute(
                select(Document).where(Document.doc_id == payload.associated_id)
            )
        ).scalar_one_or_none()
        if doc is None or (current_user.role == "PUBLIC" and not doc.is_public):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found",
            )
    elif payload.resource_type == "DATASET":
        ds = (
            await db.execute(
                select(Dataset).where(Dataset.dataset_id == payload.associated_id)
            )
        ).scalar_one_or_none()
        if ds is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Dataset not found",
            )
    elif payload.resource_type == "SIMULATION":
        sim = (
            await db.execute(
                select(SimulationRun).where(
                    SimulationRun.run_id == payload.associated_id,
                    SimulationRun.user_id == current_user.user_id,
                )
            )
        ).scalar_one_or_none()
        if sim is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Simulation run not found",
            )

    dup = (
        await db.execute(
            select(WorkspaceResource).where(
                WorkspaceResource.workspace_id == workspace_id,
                WorkspaceResource.resource_type == payload.resource_type,
                WorkspaceResource.associated_id == payload.associated_id,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Resource already linked to workspace",
        )

    resource = WorkspaceResource(
        workspace_id=workspace_id,
        resource_type=payload.resource_type,
        associated_id=payload.associated_id,
        added_by=current_user.user_id,
    )
    db.add(resource)
    await db.flush()
    await log_audit(
        db,
        action="WORKSPACE_RESOURCE_ADD",
        user_id=current_user.user_id,
        entity="workspace_resources",
        entity_id=str(resource.resource_id),
        details={
            "workspace_id": str(workspace_id),
            "resource_type": payload.resource_type,
            "associated_id": str(payload.associated_id),
        },
    )
    await db.commit()
    await db.refresh(resource)
    return resource
