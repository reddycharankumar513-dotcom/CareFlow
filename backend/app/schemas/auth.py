import uuid
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class RegisterUserRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=128)
    phone: Optional[str] = None
    preferred_language: str = Field(default="en", pattern="^(en|te|hi)$")


class MembershipSummary(BaseModel):
    organization_id: uuid.UUID
    organization_name: str
    organization_slug: str
    organization_type: str
    role_key: str
    role_name: str
    branch_id: Optional[uuid.UUID] = None
    is_default: bool


class UserProfileResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    phone: Optional[str] = None
    is_super_admin: bool
    mfa_enabled: bool
    preferred_language: str
    memberships: List[MembershipSummary]


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse
