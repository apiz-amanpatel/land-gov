from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

RoleType = Literal[
    "PUBLIC",
    "RESEARCHER",
    "POLICYMAKER",
    "GOVT_OFFICIAL",
    "INSTITUTE",
    "INDUSTRY_EXPERT",
]


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    requested_role: RoleType | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: RoleType


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    email: EmailStr
    full_name: str
    role: RoleType
    is_admin: bool
    is_active: bool
    approval_status: Literal["PENDING", "APPROVED", "REJECTED"] = "APPROVED"
    requested_role: RoleType | None = None
    created_at: datetime


class UserAdminUpdate(BaseModel):
    role: RoleType | None = None
    is_admin: bool | None = None
    is_active: bool | None = None
    approval_status: Literal["PENDING", "APPROVED", "REJECTED"] | None = None


class UserApproveRequest(BaseModel):
    role: RoleType | None = None


class AuditLogOut(BaseModel):
    log_id: int
    user_id: UUID | None = None
    user_email: str | None = None
    action: str
    entity: str | None = None
    entity_id: str | None = None
    details: dict = Field(default_factory=dict)
    created_at: datetime


class ApiIntegrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    api_id: UUID
    name: str
    endpoint: str
    auth_method: str
    status: str
    last_sync_at: datetime | None
