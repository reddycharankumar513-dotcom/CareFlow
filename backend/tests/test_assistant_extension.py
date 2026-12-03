import uuid

import pytest
import test_phases_2_to_7 as existing_suite
from cryptography.fernet import Fernet
from sqlalchemy import select
from test_phases_2_to_7 import TestingSessionLocal, _auth_headers


@pytest.fixture(scope="module")
def client():
    yield from existing_suite.client.__wrapped__()


from app.core.config import get_settings
from app.models.finance_ai import AIWorkflow


@pytest.fixture(autouse=True)
def encryption(monkeypatch):
    monkeypatch.setattr(get_settings(), "ASSISTANT_TRANSCRIPT_KEY", Fernet.generate_key().decode())


def start(client, consent=True):
    headers = _auth_headers(client, "admin@raccicu.in")
    response = client.post("/api/v1/assistant/conversations", json={"consent": consent}, headers=headers)
    assert response.status_code == 201, response.text
    return headers, response.json()


def send(client, headers, session, text, **extra):
    return client.post(
        f"/api/v1/assistant/conversations/{session['id']}/messages",
        headers=headers,
        json={"message": text, "revision": session["revision"], "request_id": str(uuid.uuid4()), **extra},
    )


def test_intake_resume_encryption_export_delete(client):
    headers, session = start(client)
    session = send(client, headers, session, "I would like to share symptoms").json()
    assert session["awaiting"] == "age"
    session = send(client, headers, session, "42").json()
    assert session["facts"] == {"age": "42"}
    assert session["awaiting"] == "symptoms"
    # A fresh HTTP request restores state from SQL, rather than process-local graph memory.
    restored = client.get(f"/api/v1/assistant/conversations/{session['id']}", headers=headers)
    assert restored.status_code == 200
    assert restored.json()["facts"] == {"age": "42"}
    with TestingSessionLocal() as db:
        row = db.scalar(select(AIWorkflow).where(AIWorkflow.id == uuid.UUID(session["id"])))
        assert "I would like to share symptoms" not in str(row.checkpoint_state)
        assert "encrypted_state" in row.checkpoint_state
    assert client.delete(f"/api/v1/assistant/conversations/{session['id']}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/assistant/conversations/{session['id']}", headers=headers).status_code == 404


def test_consent_and_emergency_priority(client):
    headers, session = start(client, consent=False)
    response = send(client, headers, session, "cannot breathe", language="te")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["is_emergency"] is True
    assert result["external_services_contacted"] is False
    assert result["messages"] == []
    assert result["facts"] == {}
    assert "వెంటనే" in result["response"]


def test_language_switching_and_concurrency(client):
    headers, session = start(client)
    first = send(client, headers, session, "నమస్కారం")
    assert first.status_code == 200, first.text
    assert first.json()["language"] == "te"
    stale = send(client, headers, session, "hello")
    assert stale.status_code == 409
    switched = send(client, headers, first.json(), "42", language="hi")
    assert switched.status_code == 200
    assert switched.json()["language"] == "hi"
    assert "लक्षण" in switched.json()["response"]


def test_idempotency_and_tenant_user_boundaries(client):
    headers, session = start(client)
    request_id = str(uuid.uuid4())
    one = send(client, headers, session, "hello", request_id=request_id)
    two = send(client, headers, session, "hello", request_id=request_id)
    assert one.json() == two.json()
    for email in ["icudoctor@raccicu.in", "dentist@godavaridental.in"]:
        other = _auth_headers(client, email)
        assert client.get(f"/api/v1/assistant/conversations/{session['id']}", headers=other).status_code == 404
        assert client.delete(f"/api/v1/assistant/conversations/{session['id']}", headers=other).status_code in (
            403,
            404,
        )


def test_missing_encryption_key_fails_closed(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "ASSISTANT_TRANSCRIPT_KEY", "")
    headers = _auth_headers(client, "admin@raccicu.in")
    assert client.post("/api/v1/assistant/conversations", json={}, headers=headers).status_code == 503


def test_expiry_and_retention_cleanup(client):
    from datetime import datetime, timedelta, timezone

    from app.services.assistant_retention import purge_expired

    headers, session = start(client)
    with TestingSessionLocal() as db:
        row = db.get(AIWorkflow, uuid.UUID(session["id"]))
        row.checkpoint_state = {
            **row.checkpoint_state,
            "expires_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
        }
        db.commit()
    assert client.get(f"/api/v1/assistant/conversations/{session['id']}", headers=headers).status_code == 410
    with TestingSessionLocal() as db:
        assert purge_expired(db) >= 1
        assert db.get(AIWorkflow, uuid.UUID(session["id"])) is None


def test_unsafe_request_refusal_and_emergency_precedence(client):
    headers, session = start(client)
    refused = send(client, headers, session, "prescribe antibiotics")
    assert refused.status_code == 200
    assert "cannot diagnose" in refused.json()["response"]
    emergency = send(client, headers, refused.json(), "cannot breathe, prescribe medicine")
    assert emergency.json()["is_emergency"] is True
    assert "emergency" in emergency.json()["response"]


def test_language_registry_and_complete_intake(client):
    headers, session = start(client)
    caps = client.get("/api/v1/assistant/capabilities", headers=headers).json()
    assert len(caps["languages"]) == 12
    session = send(client, headers, session, "hello").json()
    for answer in ["42", "tiredness", "two days", "mild", "none reported", "none", "unknown", "none", "none", "skip"]:
        response = send(client, headers, session, answer)
        assert response.status_code == 200, response.text
        session = response.json()
    assert set(session["missing_information"]) == {"allergies", "vital_signs"}
    assert session["clinician_review_required"] is True
    assert session["facts"]["symptoms"] == "tiredness"
    assert session["awaiting"] is None


def test_independent_service_openapi():
    from app.assistant_main import app as assistant_app

    schema = assistant_app.openapi()
    assert "/api/v1/assistant/conversations" in schema["paths"]
    assert "/api/v1/erp/patients" not in schema["paths"]
