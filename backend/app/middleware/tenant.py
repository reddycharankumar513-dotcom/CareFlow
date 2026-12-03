import uuid
from dataclasses import dataclass, field
from typing import Callable, Optional, Set

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db, set_tenant_rls_context
from app.core.rbac import has_permission
from app.core.security import decode_access_token, verify_firebase_id_token
from app.models.tenant import Organization, OrganizationMembership, Role, SecurityEvent, User

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class TenantContext:
    user: User
    organization: Organization
    membership: OrganizationMembership
    role_key: str
    custom_permissions: Set[str] = field(default_factory=set)

    @property
    def organization_id(self) -> uuid.UUID:
        return self.organization.id

    def can(self, permission: str) -> bool:
        return has_permission(self.role_key, permission, self.custom_permissions)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer authentication token",
        )
    token = credentials.credentials
    # Support both CareFlow JWTs and Firebase ID tokens
    user: Optional[User] = None
    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(str(payload["sub"]))
        user = db.get(User, user_id)
    except HTTPException as jwt_err:
        # Attempt Firebase verification only if configured; otherwise propagate 401
        from app.core.config import get_settings

        if get_settings().FIREBASE_PROJECT_ID:
            fb_claims = verify_firebase_id_token(token)
            fb_uid = fb_claims.get("uid")
            if fb_uid:
                user = db.scalar(select(User).where(User.firebase_uid == fb_uid))
        else:
            raise jwt_err

    if not user or user.status != "active":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user account is inactive or not found",
        )
    return user


def require_super_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform Super Admin privileges required",
        )
    return user


def get_tenant_context(
    request: Request,
    x_organization_id: Optional[str] = Header(default=None, alias="X-Organization-Id"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TenantContext:
    """
    Zero-trust tenant resolver:
    Never trusts client-supplied X-Organization-Id without verifying an active
    OrganizationMembership for the authenticated user.
    """
    target_org_uuid: Optional[uuid.UUID] = None
    if x_organization_id:
        try:
            target_org_uuid = uuid.UUID(x_organization_id.strip())
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid X-Organization-Id header UUID format",
            ) from exc

    stmt = (
        select(OrganizationMembership, Organization, Role)
        .join(Organization, OrganizationMembership.organization_id == Organization.id)
        .join(Role, OrganizationMembership.role_id == Role.id)
        .where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.status == "active",
            Organization.status == "active",
        )
    )
    if target_org_uuid:
        stmt = stmt.where(OrganizationMembership.organization_id == target_org_uuid)
    else:
        stmt = stmt.order_by(OrganizationMembership.is_default.desc())

    row = db.execute(stmt).first()
    if not row:
        if target_org_uuid:
            db.add(
                SecurityEvent(
                    organization_id=target_org_uuid,
                    user_id=user.id,
                    event_type="unauthorized_tenant_access",
                    severity="high",
                    source="tenant_middleware",
                    details={
                        "attempted_organization_id": str(target_org_uuid),
                        "path": str(request.url.path),
                    },
                )
            )
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not an active member of the requested healthcare organization",
        )

    membership, org, role = row
    set_tenant_rls_context(db, str(org.id), is_super_admin=False)
    return TenantContext(
        user=user,
        organization=org,
        membership=membership,
        role_key=role.key,
        custom_permissions=set(membership.custom_permissions or []),
    )


def require_permission(permission: str) -> Callable[..., TenantContext]:
    def _checker(ctx: TenantContext = Depends(get_tenant_context)) -> TenantContext:
        if not ctx.can(permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: missing '{permission}' for role '{ctx.role_key}'",
            )
        return ctx

    return _checker
