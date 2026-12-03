import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=120, pattern="^[a-z0-9-]+$")
    organization_type: str = Field(default="multispeciality_hospital")
    city: Optional[str] = None
    state: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    plan_code: str = Field(default="hospital")


class OrganizationUpdate(BaseModel):
    name: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    branding: Optional[Dict[str, Any]] = None
    settings: Optional[Dict[str, Any]] = None


class OrganizationOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    organization_type: str
    city: Optional[str]
    state: Optional[str]
    country: str
    phone: Optional[str]
    email: Optional[str]
    branding: Dict[str, Any]
    settings: Dict[str, Any]
    is_approved: bool
    status: str

    model_config = {"from_attributes": True}


class BranchCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=40)
    address: Optional[str] = None
    city: Optional[str] = None
    phone: Optional[str] = None
    is_main: bool = False


class BranchOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    code: str
    address: Optional[str]
    city: Optional[str]
    phone: Optional[str]
    is_main: bool
    status: str

    model_config = {"from_attributes": True}


class RoleOut(BaseModel):
    id: uuid.UUID
    key: str
    name: str
    scope: str
    is_system: bool

    model_config = {"from_attributes": True}


class SubscriptionPlanOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    description: Optional[str]
    monthly_price_inr: float
    annual_price_inr: float
    max_branches: int
    max_users: int
    ai_monthly_token_limit: int
    features: Dict[str, Any]

    model_config = {"from_attributes": True}


class AuditLogOut(BaseModel):
    id: uuid.UUID
    organization_id: Optional[uuid.UUID]
    actor_user_id: Optional[uuid.UUID]
    actor_role: Optional[str]
    action: str
    resource_type: str
    resource_id: Optional[str]
    details: Dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}
