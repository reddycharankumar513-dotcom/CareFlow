import uuid
from datetime import datetime, timedelta, timezone

import pytest
import test_phases_2_to_7 as suite
from sqlalchemy import select

from app.models.finance_ai import AIWorkflow
from app.models.hospital import Patient
from app.services.operations import local_today


@pytest.fixture(scope="module")
def client():
    yield from suite.client.__wrapped__()


def headers(client, email="admin@raccicu.in"):
    return suite._auth_headers(client, email)


def post(client, path, body, h):
    response = client.post("/api/v1/operations" + path, json=body, headers=h)
    return response


def test_live_booking_conflict_notice_cancel_and_slot_release(client):
    h = headers(client)
    doctors = client.get("/api/v1/operations/doctors", headers=h).json()
    patient = client.get("/api/v1/operations/patients", headers=h).json()[0]
    doctor = next(d for d in doctors if d["availability_schedule"].get("mon_sat"))
    day = local_today() + timedelta(days=3)
    if day.weekday() == 6:
        day += timedelta(days=1)
    path = f"/api/v1/operations/doctors/{doctor['id']}/slots?day={day}"
    available = client.get(path, headers=h).json()["slots"]
    assert available
    slot = available[0]
    body = {
        "doctor_id": doctor["id"],
        "patient_id": patient["id"],
        "slot_start": slot["start"],
        "slot_end": slot["end"],
        "reason": "Synthetic follow-up",
    }
    first = post(client, "/appointments", body, h)
    assert first.status_code == 201, first.text
    duplicate = post(client, "/appointments", body, h)
    assert duplicate.status_code == 409
    refreshed = client.get(path, headers=h).json()["slots"]
    assert slot not in refreshed  # UTC storage must agree with IST availability.
    notices = client.get("/api/v1/operations/notices", headers=h).json()
    assert any(n["kind"] == "appointment" and n["href"] == "/appointments" for n in notices)
    appt_id = first.json()["id"]
    second = refreshed[0]
    changed = client.patch(
        f"/api/v1/operations/appointments/{appt_id}",
        headers=h,
        json={**body, "slot_start": second["start"], "slot_end": second["end"]},
    )
    assert changed.status_code == 200, changed.text
    cancelled = post(client, f"/appointments/{appt_id}/cancel", {}, h)
    assert cancelled.status_code == 200
    assert second in client.get(path, headers=h).json()["slots"]


def test_stock_scan_deduplicates_and_links_to_medicine(client):
    h = headers(client, "pharmacist@raccicu.in")
    first = post(client, "/agents/run", {"task": "scan_inventory"}, h)
    assert first.status_code == 200, first.text
    assert len(first.json()["trace"]) == 5
    notices1 = client.get("/api/v1/operations/notices", headers=h).json()
    assert any(n["kind"] == "low_stock" and "/pharmacy?medicine=" in n["href"] for n in notices1)
    second = post(client, "/agents/run", {"task": "scan_inventory"}, h)
    assert second.status_code == 200
    notices2 = client.get("/api/v1/operations/notices", headers=h).json()
    assert {n["id"] for n in notices1} == {n["id"] for n in notices2}
    notice = next(n for n in notices2 if n["status"] == "unread")
    assert post(client, f"/notices/{notice['id']}/acknowledge", {}, h).status_code == 200
    with suite.TestingSessionLocal() as db:
        workflow = db.get(AIWorkflow, uuid.UUID(first.json()["workflow_id"]))
        assert workflow.checkpoint_state["trace"]


def test_receipt_replay_count_conflict_and_alert_resolution(client):
    h = headers(client, "pharmacist@raccicu.in")
    rows = client.get("/api/v1/operations/inventory", headers=h).json()
    item = next(r for r in rows if r["available"] < r["reorder_level"])
    body = {
        "pharmacy_id": item["pharmacy_id"],
        "medicine_id": item["medicine_id"],
        "batch_number": "RECEIPT-TEST",
        "expiry_date": str(local_today() + timedelta(days=365)),
        "quantity": 100,
        "unit_mrp_inr": "15.00",
        "request_id": str(uuid.uuid4()),
    }
    one = post(client, "/stock/receive", body, h)
    assert one.status_code == 201, one.text
    replay = post(client, "/stock/receive", body, h)
    assert replay.status_code == 201 and replay.json()["replayed"] is True
    updated = next(
        r
        for r in client.get("/api/v1/operations/inventory", headers=h).json()
        if r["medicine_id"] == item["medicine_id"]
    )
    assert updated["available"] == item["available"] + 100
    notices = client.get("/api/v1/operations/notices", headers=h).json()
    assert any(
        n["kind"] == "low_stock" and item["medicine_id"] in n["href"] and n["status"] == "resolved" for n in notices
    )
    count = {
        "quantity": 4,
        "expected_quantity": 100,
        "reason": "Synthetic physical count reconciliation",
        "request_id": str(uuid.uuid4()),
    }
    assert post(client, f"/stock/{one.json()['batch_id']}/count", count, h).status_code == 200
    stale = post(client, f"/stock/{one.json()['batch_id']}/count", {**count, "request_id": str(uuid.uuid4())}, h)
    assert stale.status_code == 409
    assert client.get("/api/v1/operations/stock/ledger", headers=h).json()
    label = client.get(f"/api/v1/operations/stock/{one.json()['batch_id']}/label", headers=h)
    assert label.status_code == 200 and label.json()["qr_png_base64"].startswith("iVBOR")


def test_patient_and_cross_tenant_boundaries(client):
    patient_h = headers(client, "patient@raccicu.in")
    people = client.get("/api/v1/operations/patients", headers=patient_h).json()
    assert len(people) == 1 and "Subba" in people[0]["name"]
    assert post(client, "/agents/run", {"task": "scan_inventory"}, patient_h).status_code == 403
    assert post(client, "/stock/scan", {}, patient_h).status_code == 403
    assert client.get("/api/v1/operations/stock/ledger", headers=patient_h).status_code == 403
    admin_h = headers(client)
    med = client.get("/api/v1/operations/inventory", headers=admin_h).json()[0]
    foreign = headers(client, "dentist@godavaridental.in")
    count = post(
        client,
        f"/stock/{med['batches'][0]['id']}/count",
        {
            "quantity": 0,
            "expected_quantity": 0,
            "reason": "Invalid cross tenant access",
            "request_id": str(uuid.uuid4()),
        },
        foreign,
    )
    assert count.status_code == 404
    with suite.TestingSessionLocal() as db:
        other = db.scalar(select(Patient).where(Patient.user_id.is_(None)))
        other_id = str(other.id)
    doc = client.get("/api/v1/operations/doctors", headers=patient_h).json()[0]
    tomorrow = datetime.now(timezone.utc) + timedelta(days=2)
    denied = post(
        client,
        "/appointments",
        {
            "patient_id": other_id,
            "doctor_id": doc["id"],
            "slot_start": tomorrow.isoformat(),
            "slot_end": (tomorrow + timedelta(minutes=20)).isoformat(),
        },
        patient_h,
    )
    assert denied.status_code == 404


def test_agent_reorder_requires_separate_staff_review(client):
    h = headers(client, "pharmacist@raccicu.in")
    item = client.get("/api/v1/operations/inventory", headers=h).json()[0]
    # Set a high threshold so the procurement agent has a real replenishment target.
    patch = client.patch(
        f"/api/v1/operations/medicines/{item['medicine_id']}/threshold", headers=h, json={"reorder_level": 1000}
    )
    assert patch.status_code == 200
    result = post(
        client,
        "/agents/run",
        {"task": "prepare_reorder", "pharmacy_id": item["pharmacy_id"], "medicine_id": item["medicine_id"]},
        h,
    )
    assert result.status_code == 200, result.text
    request = result.json()["result"]["procurement"]
    assert request["status"] == "pending_review" and request["quantity"] > 0
    request_id = request["request_id"]
    assert post(client, f"/reorders/{request_id}/review", {"decision": "approved"}, h).status_code == 403
    reviewed = post(client, f"/reorders/{request_id}/review", {"decision": "approved"}, headers(client))
    assert reviewed.status_code == 200 and reviewed.json()["supplier_order_placed"] is False
    assert post(client, f"/reorders/{request_id}/review", {"decision": "approved"}, headers(client)).status_code == 409


def test_assistant_hands_off_to_live_inventory_agents(client, monkeypatch):
    from cryptography.fernet import Fernet

    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "ASSISTANT_TRANSCRIPT_KEY", Fernet.generate_key().decode())
    h = headers(client)
    conversation = client.post("/api/v1/assistant/conversations", headers=h, json={"consent": True}).json()
    reply = client.post(
        f"/api/v1/assistant/conversations/{conversation['id']}/messages",
        headers=h,
        json={"message": "Check Paracetamol stock and notifications", "revision": 0, "request_id": str(uuid.uuid4())},
    )
    assert reply.status_code == 200, reply.text
    result = reply.json()
    assert "usable units" in result["response"] and "Paracetamol" in result["response"]
    assert any(link["href"].startswith("/pharmacy?medicine=") for link in result["links"])
    assert any(step["agent"] == "inventory" and step["status"] == "completed" for step in result["agent_trace"])
    emergency = client.post(
        f"/api/v1/assistant/conversations/{conversation['id']}/messages",
        headers=h,
        json={"message": "Cannot breathe, check pharmacy stock", "revision": 1, "request_id": str(uuid.uuid4())},
    )
    assert emergency.json()["is_emergency"] is True
    assert emergency.json()["links"] == []


def test_daily_scan_uses_scoped_memberships(client, monkeypatch):
    from app.services import operations_scan

    monkeypatch.setattr(operations_scan, "SessionLocal", suite.TestingSessionLocal)
    assert operations_scan.run() >= 1


def test_dispensing_checks_prescribed_medicine_and_remaining_quantity(client):
    from app.models.clinical import Prescription, PrescriptionItem
    from app.models.ecosystem import Medicine
    from app.models.hospital import Doctor

    h = headers(client, "pharmacist@raccicu.in")
    rows = client.get("/api/v1/operations/inventory", headers=h).json()
    stock = next(r for r in rows if r["requires_prescription"])
    with suite.TestingSessionLocal() as db:
        med = db.get(Medicine, uuid.UUID(stock["medicine_id"]))
        patient = db.scalar(select(Patient).where(Patient.organization_id == med.organization_id))
        doctor = db.scalar(select(Doctor).where(Doctor.organization_id == med.organization_id))
        rx = Prescription(
            organization_id=med.organization_id, patient_id=patient.id, doctor_id=doctor.id, clinician_approved=True
        )
        db.add(rx)
        db.flush()
        db.add(
            PrescriptionItem(
                organization_id=med.organization_id,
                prescription_id=rx.id,
                medicine_name=med.name,
                dosage="Synthetic clinician-entered test value",
                frequency="Synthetic",
                quantity=1,
            )
        )
        rx_id = str(rx.id)
        db.commit()
    body = {
        "pharmacy_id": stock["pharmacy_id"],
        "prescription_id": rx_id,
        "items": [{"medicine_id": stock["medicine_id"], "quantity": 1}],
    }
    first = client.post("/api/v1/ecosystem/pharmacy/dispense", headers=h, json=body)
    assert first.status_code == 201, first.text
    repeated = client.post("/api/v1/ecosystem/pharmacy/dispense", headers=h, json=body)
    assert repeated.status_code == 400
    assert "remaining quantity" in repeated.json()["detail"]
