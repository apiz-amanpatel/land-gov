from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

MemberRole = Literal["OWNER", "EDITOR", "VIEWER"]
ResourceType = Literal["DOCUMENT", "DATASET", "SIMULATION"]


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class WorkspaceMemberCreate(BaseModel):
    user_id: UUID
    member_role: MemberRole


class WorkspaceMemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    workspace_id: UUID
    user_id: UUID
    member_role: MemberRole
    joined_at: datetime


class WorkspaceResourceCreate(BaseModel):
    resource_type: ResourceType
    associated_id: UUID


class WorkspaceResourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    resource_id: UUID
    workspace_id: UUID
    resource_type: ResourceType
    associated_id: UUID
    added_by: UUID | None = None
    added_at: datetime


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    workspace_id: UUID
    name: str
    description: str | None = None
    owner_id: UUID
    created_at: datetime


class WorkspaceDetailOut(WorkspaceOut):
    members: list[WorkspaceMemberOut] = []
    resources: list[WorkspaceResourceOut] = []
