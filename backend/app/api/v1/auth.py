from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.middleware.tenant import get_current_user
from app.models.tenant import Organization, OrganizationMembership, Role, User
from app.schemas.auth import (
    LoginRequest,
    MembershipSummary,
    RegisterUserRequest,
    TokenResponse,
    UserProfileResponse,
)
from app.services.audit import record_audit_log, record_security_event

router = APIRouter(prefix="/auth", tags=["Authentication & Identity"])


def _build_user_profile(db: Session, user: User) -> UserProfileResponse:
    rows = db.execute(
        select(OrganizationMembership, Organization, Role)
        .join(Organization, OrganizationMembership.organization_id == Organization.id)
        .join(Role, OrganizationMembership.role_id == Role.id)
        .where(OrganizationMembership.user_id == user.id, OrganizationMembership.status == "active")
    ).all()
    memberships: List[MembershipSummary] = [
        MembershipSummary(
            organization_id=org.id,
            organization_name=org.name,
            organization_slug=org.slug,
            organization_type=org.organization_type,
            role_key=role.key,
            role_name=role.name,
            branch_id=mem.branch_id,
            is_default=mem.is_default,
        )
        for mem, org, role in rows
    ]
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        is_super_admin=user.is_super_admin,
        mfa_enabled=user.mfa_enabled,
        preferred_language=user.preferred_language,
        memberships=memberships,
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash or ""):
        record_security_event(
            db,
            organization_id=None,
            user_id=user.id if user else None,
            event_type="failed_login",
            severity="low",
            source="auth_api",
            details={"email": payload.email.lower()},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    user.last_login_at = datetime.now(timezone.utc)
    profile = _build_user_profile(db, user)
    default_org_id = str(profile.memberships[0].organization_id) if profile.memberships else None
    token = create_access_token(
        subject=str(user.id),
        email=user.email,
        is_super_admin=user.is_super_admin,
        default_org_id=default_org_id,
    )
    record_audit_log(
        db,
        organization_id=profile.memberships[0].organization_id if profile.memberships else None,
        actor_user_id=user.id,
        actor_role=profile.memberships[0].role_key if profile.memberships else ("platform_super_admin" if user.is_super_admin else None),
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
    )
    db.commit()
    return TokenResponse(access_token=token, user=profile)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_patient_user(payload: RegisterUserRequest, db: Session = Depends(get_db)):
    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        phone=payload.phone,
        preferred_language=payload.preferred_language,
        password_hash=hash_password(payload.password),
        status="active",
    )
    db.add(user)
    db.flush()

    # Attach self-registered users as patient on default active tenant if available
    default_org = db.scalar(select(Organization).where(Organization.slug == "racc-icu-rajahmundry"))
    patient_role = db.scalar(select(Role).where(Role.key == "patient"))
    if default_org and patient_role:
        db.add(
            OrganizationMembership(
                user_id=user.id,
                organization_id=default_org.id,
                role_id=patient_role.id,
                is_default=True,
            )
        )
    db.commit()

    profile = _build_user_profile(db, user)
    token = create_access_token(
        subject=str(user.id),
        email=user.email,
        is_super_admin=False,
        default_org_id=str(default_org.id) if default_org else None,
    )
    return TokenResponse(access_token=token, user=profile)


@router.get("/me", response_model=UserProfileResponse)
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _build_user_profile(db, user)


@router.get("/demo-directory")
def get_demo_accounts_directory(db: Session = Depends(get_db)):
    """Lists synthetic demonstration users (no credentials exposed in response)."""
    from app.core.config import get_settings

    if get_settings().APP_ENV == "production":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not available in production")
    rows = db.execute(
        select(User.email, User.full_name, Role.key, Role.name, Organization.name, Organization.id)
        .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
        .join(Role, OrganizationMembership.role_id == Role.id)
        .join(Organization, OrganizationMembership.organization_id == Organization.id)
        .order_by(Organization.name, Role.name)
    ).all()
    super_admins = db.scalars(select(User).where(User.is_super_admin.is_(True))).all()
    items = [
        {
            "email": sa.email,
            "full_name": sa.full_name,
            "role_key": "platform_super_admin",
            "role_name": "Platform Super Admin",
            "organization_name": "CareFlow SaaS Platform",
            "organization_id": None,
        }
        for sa in super_admins
    ]
    for email, full_name, rkey, rname, oname, oid in rows:
        items.append(
            {
                "email": email,
                "full_name": full_name,
                "role_key": rkey,
                "role_name": rname,
                "organization_name": oname,
                "organization_id": str(oid),
            }
        )
    return {"synthetic_demo_only": True, "accounts": items}
