"""Refresh date-based inventory notices. Schedule daily in the backend environment."""

from sqlalchemy import select

from app.core.database import SessionLocal, set_tenant_rls_context
from app.middleware.tenant import TenantContext
from app.models.tenant import Organization, OrganizationMembership, Role, User
from app.services.operations import scan_inventory


def run():
    # Resolve a real authorized active member after setting each tenant's RLS context.
    from app.core.rbac import has_permission

    scanned = 0
    with SessionLocal() as db:
        organizations = db.scalars(select(Organization).where(Organization.status == "active")).all()
        for organization in organizations:
            set_tenant_rls_context(db, str(organization.id))
            candidates = db.execute(
                select(OrganizationMembership, Role, User)
                .join(Role, OrganizationMembership.role_id == Role.id)
                .join(User, OrganizationMembership.user_id == User.id)
                .where(
                    OrganizationMembership.organization_id == organization.id,
                    OrganizationMembership.status == "active",
                    User.status == "active",
                )
            ).all()
            for membership, role, user in candidates:
                permissions = set(membership.custom_permissions or [])
                if not all(
                    has_permission(role.key, permission, permissions)
                    for permission in ("pharmacy:update", "pharmacy:read")
                ):
                    continue
                ctx = TenantContext(user, organization, membership, role.key, permissions)
                scan_inventory(db, ctx)
                db.commit()
                scanned += 1
                break
            else:
                db.rollback()
    return scanned


if __name__ == "__main__":
    print(f"Refreshed inventory alerts for {run()} organizations")
