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
    created_at: datetime


class UserAdminUpdate(BaseModel):
    role: RoleType | None = None
    is_admin: bool | None = None
    is_active: bool | None = None


class ApiIntegrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    api_id: UUID
    name: str
    endpoint: str
    auth_method: str
    status: str
    last_sync_at: datetime | None
