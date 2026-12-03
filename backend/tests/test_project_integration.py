from datetime import datetime, timedelta, timezone

import pytest
import test_phases_2_to_7 as suite
from sqlalchemy import select

from app.models.finance_ai import Notification
from app.models.hospital import Appointment, Doctor, Patient
from app.models.tenant import User
from app.services.operations import IST, aware, local_today


@pytest.fixture(scope="module")
def client():
    yield from suite.client.__wrapped__()


def test_previous_hospital_notifications_join_the_same_center(client):
    admin = suite._auth_headers(client, "admin@raccicu.in")
    patient = suite._auth_headers(client, "patient@raccicu.in")
    with suite.TestingSessionLocal() as db:
        admin_user = db.scalar(select(User).where(User.email == "admin@raccicu.in"))
        patient_user = db.scalar(select(User).where(User.email == "patient@raccicu.in"))
        org_id = admin["X-Organization-Id"]
        import uuid

        entries = [
            Notification(
                organization_id=uuid.UUID(org_id),
                user_id=user_id,
                channel="in_app",
                title=title,
                safe_preview="Synthetic project integration notice",
                status="delivered",
            )
            for user_id, title in [
                (admin_user.id, "Legacy admin integration notice"),
                (patient_user.id, "Legacy private patient notice"),
                (None, "Legacy hospital broadcast"),
            ]
        ]
        db.add_all(entries)
        db.flush()
        admin_id, patient_id, broadcast_id = [str(row.id) for row in entries]
        db.commit()
    admin_notices = client.get("/api/v1/operations/notices", headers=admin).json()
    patient_notices = client.get("/api/v1/operations/notices", headers=patient).json()
    assert {admin_id, broadcast_id} <= {n["id"] for n in admin_notices}
    assert patient_id not in {n["id"] for n in admin_notices}
    assert patient_id in {n["id"] for n in patient_notices}
    assert admin_id not in {n["id"] for n in patient_notices}
    assert broadcast_id not in {n["id"] for n in patient_notices}
    assert (
        client.post(f"/api/v1/operations/notices/{admin_id}/acknowledge", headers=admin).json()["status"]
        == "acknowledged"
    )
    assert client.post(f"/api/v1/operations/notices/{patient_id}/acknowledge", headers=admin).status_code == 404


def test_original_notification_writer_is_connected_to_new_ui_api(client):
    h = suite._auth_headers(client, "admin@raccicu.in")
    response = client.post(
        "/api/v1/automation/notifications",
        headers=h,
        json={
            "channel": "in_app",
            "title": "Connected hospital update",
            "safe_preview": "Synthetic operational update",
            "consent_verified": True,
        },
    )
    assert response.status_code == 200, response.text
    notice_id = response.json()["id"]
    merged = client.get("/api/v1/operations/notices", headers=h).json()
    assert any(n["id"] == notice_id and n["source"] == "hospital" and n["status"] == "unread" for n in merged)
    assert client.post(f"/api/v1/operations/notices/{notice_id}/acknowledge", headers=h).status_code == 200
    original = client.get("/api/v1/automation/notifications", headers=h).json()
    assert next(n for n in original if n["id"] == notice_id)["status"] == "acknowledged"


def test_dashboard_uses_clinic_day_and_connected_inventory_rules(client):
    h = suite._auth_headers(client, "admin@raccicu.in")
    import uuid

    org = uuid.UUID(h["X-Organization-Id"])
    with suite.TestingSessionLocal() as db:
        doc = db.scalar(select(Doctor).where(Doctor.organization_id == org))
        patient = db.scalar(select(Patient).where(Patient.organization_id == org))
        today = datetime.combine(local_today(), datetime.min.time(), IST).astimezone(timezone.utc)
        for offset, status in [(2, "confirmed"), (4, "cancelled"), (-3, "confirmed"), (27, "confirmed")]:
            start = today + timedelta(hours=offset)
            db.add(
                Appointment(
                    organization_id=org,
                    patient_id=patient.id,
                    doctor_id=doc.id,
                    slot_start=start,
                    slot_end=start + timedelta(minutes=20),
                    status=status,
                )
            )
        db.commit()
        rows = db.scalars(select(Appointment).where(Appointment.organization_id == org)).all()
        expected = sum(
            today <= aware(a.slot_start) < today + timedelta(days=1) and a.status not in {"cancelled", "no_show"}
            for a in rows
        )
    item = client.get("/api/v1/operations/inventory", headers=h).json()[0]
    response = client.patch(
        f"/api/v1/operations/medicines/{item['medicine_id']}/threshold", headers=h, json={"reorder_level": 1000}
    )
    assert response.status_code == 200
    scan = client.post("/api/v1/operations/stock/scan", headers=h).json()
    dashboard = client.get("/api/v1/finance/analytics/dashboard", headers=h)
    assert dashboard.status_code == 200, dashboard.text
    assert dashboard.json()["kpis"]["todays_appointments"] == expected
    assert dashboard.json()["kpis"]["inventory_alerts"] == scan["active_alerts"]
