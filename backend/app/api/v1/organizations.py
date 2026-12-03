import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.middleware.tenant import TenantContext, require_permission, require_super_admin
from app.models.tenant import (
    AuditLog,
    Branch,
    Organization,
    Role,
    SecurityEvent,
    Subscription,
    SubscriptionPlan,
    User,
)
from app.schemas.tenant import (
    AuditLogOut,
    BranchCreate,
    BranchOut,
    OrganizationCreate,
    OrganizationOut,
    OrganizationUpdate,
    RoleOut,
    SubscriptionPlanOut,
)
from app.services.audit import record_audit_log

router = APIRouter(tags=["Organizations & Platform Governance"])


@router.get("/organization/current", response_model=OrganizationOut)
def get_current_organization(ctx: TenantContext = Depends(require_permission("organizations:read"))):
    return ctx.organization


@router.patch("/organization/current", response_model=OrganizationOut)
def update_current_organization(
    payload: OrganizationUpdate,
    ctx: TenantContext = Depends(require_permission("organizations:update")),
    db: Session = Depends(get_db),
):
    org = ctx.organization
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(org, field, value)
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="organization.updated",
        resource_type="organization",
        resource_id=str(org.id),
    )
    db.commit()
    db.refresh(org)
    return org


@router.get("/organization/branches", response_model=List[BranchOut])
def list_branches(
    ctx: TenantContext = Depends(require_permission("organizations:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Branch).where(Branch.organization_id == ctx.organization_id).order_by(Branch.is_main.desc())
    ).all()


@router.post("/organization/branches", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
def create_branch(
    payload: BranchCreate,
    ctx: TenantContext = Depends(require_permission("organizations:update")),
    db: Session = Depends(get_db),
):
    branch = Branch(organization_id=ctx.organization_id, **payload.model_dump())
    db.add(branch)
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="branch.created",
        resource_type="branch",
        details={"code": payload.code},
    )
    db.commit()
    db.refresh(branch)
    return branch


@router.get("/organization/roles", response_model=List[RoleOut])
def list_roles(
    ctx: TenantContext = Depends(require_permission("organizations:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Role).where((Role.organization_id.is_(None)) | (Role.organization_id == ctx.organization_id))
    ).all()


@router.get("/organization/audit-logs", response_model=List[AuditLogOut])
def list_organization_audit_logs(
    limit: int = 50,
    ctx: TenantContext = Depends(require_permission("audit_logs:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(AuditLog)
        .where(AuditLog.organization_id == ctx.organization_id)
        .order_by(AuditLog.created_at.desc())
        .limit(min(limit, 200))
    ).all()


# --- Platform Super Admin Routes (Strict separation from PHI medical records) ---


@router.get("/platform/plans", response_model=List[SubscriptionPlanOut])
def list_subscription_plans(db: Session = Depends(get_db)):
    return db.scalars(select(SubscriptionPlan).order_by(SubscriptionPlan.monthly_price_inr.asc())).all()


@router.get("/platform/organizations", response_model=List[OrganizationOut])
def platform_list_organizations(
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    return db.scalars(select(Organization).order_by(Organization.created_at.desc())).all()


@router.post("/platform/organizations", response_model=OrganizationOut, status_code=status.HTTP_201_CREATED)
def platform_register_organization(
    payload: OrganizationCreate,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    if db.scalar(select(Organization).where(Organization.slug == payload.slug)):
        raise HTTPException(status_code=409, detail="Organization slug already exists")
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == payload.plan_code))
    if not plan:
        raise HTTPException(status_code=404, detail="Subscription plan not found")

    org = Organization(
        name=payload.name,
        slug=payload.slug,
        organization_type=payload.organization_type,
        city=payload.city,
        state=payload.state,
        phone=payload.phone,
        email=payload.email,
        is_approved=True,
        status="active",
        branding={"primaryColor": "#0F2942", "accentColor": "#0D9488"},
    )
    db.add(org)
    db.flush()
    db.add(Subscription(organization_id=org.id, plan_id=plan.id, billing_cycle="monthly", status="active"))
    record_audit_log(
        db,
        organization_id=org.id,
        actor_user_id=admin.id,
        actor_role="platform_super_admin",
        action="platform.organization.created",
        resource_type="organization",
        resource_id=str(org.id),
    )
    db.commit()
    db.refresh(org)
    return org


@router.post("/platform/organizations/{org_id}/status", response_model=OrganizationOut)
def platform_update_organization_status(
    org_id: uuid.UUID,
    new_status: str,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    if new_status not in {"active", "suspended"}:
        raise HTTPException(status_code=400, detail="Status must be 'active' or 'suspended'")
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    org.status = new_status
    org.is_approved = new_status == "active"
    record_audit_log(
        db,
        organization_id=org.id,
        actor_user_id=admin.id,
        actor_role="platform_super_admin",
        action=f"platform.organization.{new_status}",
        resource_type="organization",
        resource_id=str(org.id),
    )
    db.commit()
    db.refresh(org)
    return org


@router.get("/platform/overview")
def platform_overview(
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    total_orgs = db.scalar(select(func.count(Organization.id))) or 0
    active_orgs = db.scalar(select(func.count(Organization.id)).where(Organization.status == "active")) or 0
    total_users = db.scalar(select(func.count(User.id))) or 0
    sec_events = db.scalar(select(func.count(SecurityEvent.id))) or 0
    return {
        "total_organizations": total_orgs,
        "active_organizations": active_orgs,
        "total_platform_users": total_users,
        "security_events_logged": sec_events,
        "phi_access_policy": "RESTRICTED: Super Admin requires explicit logged support ticket for clinical PHI",
    }
