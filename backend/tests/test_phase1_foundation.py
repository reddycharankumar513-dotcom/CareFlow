import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

os.environ["DATABASE_URL"] = "sqlite:///./test_phase1.db"
os.environ["APP_ENV"] = "test"

from app.core.database import Base, get_db  # noqa: E402
from app.core.rbac import CANONICAL_ROLES, has_permission  # noqa: E402
from app.main import app  # noqa: E402
from app.models.tenant import SecurityEvent  # noqa: E402
from app.services.seed import DEMO_PASSWORD, ensure_seed_data  # noqa: E402

TEST_ENGINE = create_engine("sqlite:///./test_phase1.db", connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE, expire_on_commit=False)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=TEST_ENGINE)
    Base.metadata.create_all(bind=TEST_ENGINE)
    with TestingSessionLocal() as db:
        ensure_seed_data(db)
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=TEST_ENGINE)


def _login(client: TestClient, email: str) -> dict:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_health_and_openapi(client: TestClient):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"

    openapi = client.get("/api/v1/openapi.json")
    assert openapi.status_code == 200
    assert openapi.json()["info"]["title"] == "CareFlow Healthcare Automation Platform API"


def test_canonical_roles_and_super_admin_phi_boundary():
    assert len(CANONICAL_ROLES) == 20
    assert has_permission("platform_super_admin", "organizations:read") is True
    assert has_permission("platform_super_admin", "patient_medical_records:read") is False
    assert has_permission("platform_super_admin", "icu_records:read") is False
    assert has_permission("platform_super_admin", "prescriptions:read") is False
    assert has_permission("icu_doctor", "icu_records:approve") is True


def test_auth_and_zero_trust_tenant_isolation(client: TestClient):
    racc_login = _login(client, "admin@raccicu.in")
    racc_token = racc_login["access_token"]
    racc_org_id = racc_login["user"]["memberships"][0]["organization_id"]

    # RACC admin can read their own organization
    org_resp = client.get(
        "/api/v1/organization/current",
        headers={"Authorization": f"Bearer {racc_token}", "X-Organization-Id": racc_org_id},
    )
    assert org_resp.status_code == 200
    assert org_resp.json()["slug"] == "racc-icu-rajahmundry"

    # Dental clinic owner tries to spoof X-Organization-Id for RACC ICU Hospital -> MUST fail with 403
    dental_login = _login(client, "dentist@godavaridental.in")
    dental_token = dental_login["access_token"]
    spoof_resp = client.get(
        "/api/v1/organization/current",
        headers={"Authorization": f"Bearer {dental_token}", "X-Organization-Id": racc_org_id},
    )
    assert spoof_resp.status_code == 403

    # Verify unauthorized tenant access attempt was logged in security_events
    with TestingSessionLocal() as db:
        sec = db.scalar(
            select(SecurityEvent).where(SecurityEvent.event_type == "unauthorized_tenant_access")
        )
        assert sec is not None
        assert str(sec.organization_id) == racc_org_id


def test_super_admin_governance_and_subscription_plans(client: TestClient):
    plans = client.get("/api/v1/platform/plans")
    assert plans.status_code == 200
    assert len(plans.json()) == 4

    sa = _login(client, "superadmin@careflow.in")
    sa_token = sa["access_token"]
    orgs = client.get("/api/v1/platform/organizations", headers={"Authorization": f"Bearer {sa_token}"})
    assert orgs.status_code == 200
    assert len(orgs.json()) >= 2

    overview = client.get("/api/v1/platform/overview", headers={"Authorization": f"Bearer {sa_token}"})
    assert overview.status_code == 200
    assert "RESTRICTED" in overview.json()["phi_access_policy"]
