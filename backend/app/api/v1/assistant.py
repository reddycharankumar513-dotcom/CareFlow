"""Versioned, tenant-scoped assistant with encrypted SQL state and deletion/export."""

import json
import uuid
from datetime import datetime, timedelta, timezone

from ai_engine.assistant import FIELDS, INTAKE_GRAPH, LANGUAGES, language_for
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.middleware.tenant import TenantContext, require_permission
from app.models.finance_ai import AIWorkflow
from app.services.audit import record_audit_log

router = APIRouter(prefix="/assistant", tags=["Multilingual Assistant Extension"])


def cipher():
    key = get_settings().ASSISTANT_TRANSCRIPT_KEY
    if not key:
        raise HTTPException(503, "Assistant encryption key is not configured")
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError) as exc:
        raise HTTPException(503, "Assistant encryption key is invalid") from exc


def pack(state):
    return cipher().encrypt(json.dumps(state, ensure_ascii=False).encode()).decode()


def unpack(row):
    try:
        return json.loads(cipher().decrypt(row.checkpoint_state["encrypted_state"]).decode())
    except (InvalidToken, KeyError, ValueError) as exc:
        raise HTTPException(503, "Conversation state could not be decrypted") from exc


def audit(db, ctx, action, row):
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action=action,
        resource_type="assistant_conversation",
        resource_id=str(row.id),
    )


def owned(db, ctx, conversation_id, allow_expired=False):
    row = db.scalar(
        select(AIWorkflow).where(
            AIWorkflow.id == conversation_id,
            AIWorkflow.organization_id == ctx.organization_id,
            AIWorkflow.initiated_by_user_id == ctx.user.id,
            AIWorkflow.intent == "assistant_conversation",
        )
    )
    if row is None:
        raise HTTPException(404, "Conversation not found")
    if not allow_expired and row.checkpoint_state["expires_at"] <= datetime.now(timezone.utc).isoformat():
        raise HTTPException(410, "Conversation expired; delete it or start a new conversation")
    return row


def public(row, state):
    return {
        "id": str(row.id),
        "revision": row.checkpoint_state["revision"],
        "expires_at": row.checkpoint_state["expires_at"],
        "language": state["language"],
        "consent": state["consent"],
        "messages": state["messages"],
        "facts": state.get("facts", {}),
        "awaiting": state.get("awaiting"),
        "is_emergency": state.get("is_emergency", False),
        "missing_information": [
            f
            for f in FIELDS
            if f not in state.get("facts", {}) or state["facts"][f].strip().lower() in {"unknown", "skip", "not known"}
        ],
        "clinician_review_required": True,
        "provider": "deterministic_intake",
        "external_services_contacted": False,
        "response": state.get("response"),
        "links": state.get("links", []),
        "agent_trace": state.get("agent_trace", []),
        "sources": state.get("sources", []),
        "safety_validation": "prototype_requires_clinician_and_native_language_review",
    }


class StartRequest(BaseModel):
    language: str = Field(default="en", max_length=8)
    consent: bool = False
    retention_days: int = Field(default=7, ge=1, le=30)


class MessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    language: str = Field(default="auto", max_length=8)
    revision: int = Field(ge=0)
    request_id: uuid.UUID


@router.get("/capabilities")
def capabilities(ctx: TenantContext = Depends(require_permission("ai_workflows:read"))):
    return {
        "languages": [
            {"code": k, "name": v, "conversation_supported": k in {"en", "te", "hi"}} for k, v in LANGUAGES.items()
        ],
        "mode": "deterministic_intake",
        "voice": False,
        "external_models": False,
        "raw_audio_storage": False,
        "medical_guidance_validated": False,
        "widget": False,
        "telephony": False,
        "whatsapp": False,
    }


@router.post("/conversations", status_code=201)
def start(
    payload: StartRequest,
    ctx: TenantContext = Depends(require_permission("ai_workflows:create")),
    db: Session = Depends(get_db),
):
    if payload.language not in LANGUAGES:
        raise HTTPException(422, "Unsupported language")
    state = {"language": payload.language, "consent": payload.consent, "facts": {}, "messages": [], "awaiting": None}
    row = AIWorkflow(
        organization_id=ctx.organization_id,
        initiated_by_user_id=ctx.user.id,
        thread_id=f"assistant-{uuid.uuid4()}",
        intent="assistant_conversation",
        status="active",
        requires_approval=False,
        checkpoint_state={
            "revision": 0,
            "encrypted_state": pack(state),
            "expires_at": (datetime.now(timezone.utc) + timedelta(days=payload.retention_days)).isoformat(),
        },
    )
    db.add(row)
    db.flush()
    audit(db, ctx, "assistant.create", row)
    db.commit()
    return public(row, state)


@router.get("/conversations")
def conversations(ctx: TenantContext = Depends(require_permission("ai_workflows:read")), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(AIWorkflow)
        .where(
            AIWorkflow.organization_id == ctx.organization_id,
            AIWorkflow.initiated_by_user_id == ctx.user.id,
            AIWorkflow.intent == "assistant_conversation",
        )
        .order_by(AIWorkflow.created_at.desc())
        .limit(100)
    ).all()
    now = datetime.now(timezone.utc).isoformat()
    return [
        {"id": str(r.id), "created_at": r.created_at, "expires_at": r.checkpoint_state["expires_at"]}
        for r in rows
        if r.checkpoint_state["expires_at"] > now
    ]


@router.get("/conversations/{conversation_id}")
def export(
    conversation_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("ai_workflows:read")),
    db: Session = Depends(get_db),
):
    row = owned(db, ctx, conversation_id)
    result = public(row, unpack(row))
    audit(db, ctx, "assistant.export", row)
    db.commit()
    return result


@router.post("/conversations/{conversation_id}/messages")
def message(
    conversation_id: uuid.UUID,
    payload: MessageRequest,
    ctx: TenantContext = Depends(require_permission("ai_workflows:create")),
    db: Session = Depends(get_db),
):
    row = owned(db, ctx, conversation_id)
    if payload.language not in LANGUAGES and payload.language != "auto":
        raise HTTPException(422, "Unsupported language")
    state = unpack(row)
    request_id = str(payload.request_id)
    if request_id in state.get("request_ids", []):
        return public(row, state)
    old = row.checkpoint_state
    if old["revision"] != payload.revision:
        raise HTTPException(409, "Conversation changed; reload before sending")
    if len(state["messages"]) >= 200 or len(state.get("request_ids", [])) >= 100:
        raise HTTPException(409, "Conversation limit reached; export and start a new session")
    language = language_for(payload.message, payload.language, state["language"])
    from app.services.operations_assistant import operational_reply

    result = operational_reply(db, ctx, payload.message) if state["consent"] else None
    if result is None:
        result = INTAKE_GRAPH.invoke({**state, "message": payload.message, "language": language})
        result["links"] = []
        result["agent_trace"] = []
    result["language"] = language

    state.update({k: v for k, v in result.items() if k != "message"})
    # Without consent, run safety screening but persist no user health information.
    if state["consent"]:
        state["messages"].extend(
            [{"role": "user", "text": payload.message}, {"role": "assistant", "text": result["response"]}]
        )
    state["request_ids"] = [*state.get("request_ids", []), request_id]
    checkpoint = {**old, "revision": old["revision"] + 1, "encrypted_state": pack(state)}
    changed = db.execute(
        update(AIWorkflow)
        .where(AIWorkflow.id == row.id, AIWorkflow.checkpoint_state["revision"].as_integer() == payload.revision)
        .values(checkpoint_state=checkpoint)
        .execution_options(synchronize_session=False)
    )
    if changed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Concurrent update; reload before sending")
    if result["is_emergency"]:
        audit(db, ctx, "assistant.emergency_escalation_recorded", row)
    db.commit()
    db.refresh(row)
    return {**public(row, state), "response": result["response"]}


@router.delete("/conversations/{conversation_id}")
def delete(
    conversation_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("ai_workflows:create")),
    db: Session = Depends(get_db),
):
    row = owned(db, ctx, conversation_id, allow_expired=True)
    audit(db, ctx, "assistant.delete", row)
    db.delete(row)
    db.commit()
    return {"deleted": True}
