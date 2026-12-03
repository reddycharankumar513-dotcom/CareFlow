import hashlib
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

# Ensure careflow root is on sys.path so ai_engine imports cleanly from backend/
_CAREFLOW_ROOT = str(Path(__file__).resolve().parents[4])
if _CAREFLOW_ROOT not in sys.path:
    sys.path.insert(0, _CAREFLOW_ROOT)

from ai_engine.agents.role_cards import AGENT_ROLE_CARDS  # noqa: E402
from ai_engine.graphs.careflow_graph import CAREFLOW_GRAPH  # noqa: E402
from ai_engine.guardrails.safety import detect_prompt_injection, sanitize_untrusted_document_text  # noqa: E402
from ai_engine.rag.retriever import query_tenant_knowledge_base  # noqa: E402

from app.core.database import get_db  # noqa: E402
from app.middleware.tenant import TenantContext, require_permission  # noqa: E402
from app.models.finance_ai import AIAgentLog, AIWorkflow, Document, KnowledgeBaseEntry  # noqa: E402
from app.models.tenant import ApprovalRequest  # noqa: E402
from app.services.audit import record_audit_log, record_security_event  # noqa: E402

router = APIRouter(prefix="/ai", tags=["LangGraph Multi-Agent AI, RAG & Vision (Phase 6)"])


class AIChatRequest(BaseModel):
    message: str = Field(min_length=2, max_length=2000)
    language: str = Field(default="en", pattern="^(en|te|hi)$")
    thread_id: Optional[str] = Field(default=None, min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_-]+$")


class KnowledgeEntryCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    category: str = Field(default="hospital_policy")
    content: str = Field(min_length=10)


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    notes: Optional[str] = None


@router.get("/agents/role-cards")
def get_agent_role_cards(ctx: TenantContext = Depends(require_permission("ai_workflows:read"))):
    return {
        "total_agents": len(AGENT_ROLE_CARDS),
        "agents": [
            {
                "agent_key": c.agent_key,
                "title": c.title,
                "responsibility": c.responsibility,
                "available_tools": c.available_tools,
                "readable_data": c.readable_data,
                "writable_data": c.writable_data,
                "actions_requiring_approval": c.actions_requiring_approval,
                "prohibited_actions": c.prohibited_actions,
            }
            for c in AGENT_ROLE_CARDS.values()
        ],
    }


@router.post("/chat")
def run_multi_agent_chat(
    payload: AIChatRequest,
    ctx: TenantContext = Depends(require_permission("ai_workflows:create")),
    db: Session = Depends(get_db),
):
    thread_id = payload.thread_id or f"cf-{ctx.organization_id}-{uuid.uuid4().hex[:10]}"
    wf = None
    if payload.thread_id:
        wf = db.scalar(select(AIWorkflow).where(
            AIWorkflow.thread_id == thread_id,
            AIWorkflow.organization_id == ctx.organization_id,
            AIWorkflow.initiated_by_user_id == ctx.user.id,
        ))
        if wf is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        if wf.status == "awaiting_approval":
            raise HTTPException(status_code=409, detail="Conversation is awaiting human review")
    checkpoint_id = f"{ctx.organization_id}:{ctx.user.id}:{thread_id}"
    citations = query_tenant_knowledge_base(db, ctx.organization_id, payload.message, top_k=3)

    initial_state = {
        "thread_id": thread_id,
        "organization_id": str(ctx.organization_id),
        "user_id": str(ctx.user.id),
        "role_key": ctx.role_key,
        "language": payload.language,
        "user_message": payload.message,
        "sanitized_message": payload.message,
        "is_emergency": False,
        "injection_detected": False,
        "safety_warnings": [],
        "intent": "",
        "selected_agent": "supervisor",
        "routing_reason": "",
        "citations": citations,
        "tool_results": {"summary": f"Tenant '{ctx.organization.name}' context verified"},
        "draft_payload": None,
        "requires_approval": False,
        "approval_action_type": None,
        "approval_request_id": None,
        "approval_status": None,
        "provider_used": "deterministic_fallback",
        "final_response": "",
    }

    result = CAREFLOW_GRAPH.invoke(initial_state, config={"configurable": {"thread_id": checkpoint_id}})

    if result.get("injection_detected"):
        record_security_event(
            db,
            organization_id=ctx.organization_id,
            user_id=ctx.user.id,
            event_type="ai_prompt_injection_blocked",
            severity="high",
            source="langgraph_guardrail",
            details={"thread_id": thread_id, "warnings": result.get("safety_warnings", [])},
        )

    if wf is None:
        wf = AIWorkflow(
            organization_id=ctx.organization_id,
            thread_id=thread_id,
            initiated_by_user_id=ctx.user.id,
            intent=result.get("intent", "unknown"),
        )
        db.add(wf)
    wf.intent = result.get("intent", "unknown")
    wf.checkpoint_state = {
        "selected_agent": result.get("selected_agent"),
        "is_emergency": result.get("is_emergency"),
        "language": payload.language,
    }
    wf.requires_approval = bool(result.get("requires_approval"))
    wf.status = "awaiting_approval" if wf.requires_approval else "completed"
    db.flush()

    db.add(
        AIAgentLog(
            organization_id=ctx.organization_id,
            workflow_id=wf.id,
            agent_name=result.get("selected_agent", "supervisor"),
            provider=result.get("provider_used", "deterministic_fallback"),
            action_summary=result.get("routing_reason", "Completed"),
            tokens_used=len(payload.message.split()) * 4,
        )
    )

    approval_id = None
    if result.get("requires_approval"):
        req = ApprovalRequest(
            organization_id=ctx.organization_id,
            request_type=result.get("approval_action_type") or "ai_action_review",
            target_resource="ai_workflow",
            target_id=str(wf.id),
            requested_by_user_id=ctx.user.id,
            required_role_key="doctor" if result.get("selected_agent") == "clinical_documentation" else "hospital_admin",
            payload={"thread_id": thread_id, "user_message": result.get("sanitized_message"), "agent": result.get("selected_agent")},
            reason="HITL approval gate triggered by LangGraph supervisor policy",
            status="pending",
        )
        db.add(req)
        db.flush()
        approval_id = str(req.id)

    db.commit()
    return {
        "thread_id": thread_id,
        "workflow_id": str(wf.id),
        "selected_agent": result.get("selected_agent"),
        "intent": result.get("intent"),
        "is_emergency": result.get("is_emergency"),
        "injection_detected": result.get("injection_detected"),
        "requires_approval": result.get("requires_approval"),
        "approval_request_id": approval_id,
        "provider_used": result.get("provider_used"),
        "citations": citations,
        "response": result.get("final_response"),
    }


@router.get("/approvals")
def list_approvals(
    ctx: TenantContext = Depends(require_permission("approvals:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(ApprovalRequest)
        .where(ApprovalRequest.organization_id == ctx.organization_id)
        .order_by(ApprovalRequest.created_at.desc())
    ).all()


@router.post("/approvals/{approval_id}/decide")
def decide_approval(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    ctx: TenantContext = Depends(require_permission("approvals:approve")),
    db: Session = Depends(get_db),
):
    req = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == approval_id, ApprovalRequest.organization_id == ctx.organization_id
        )
    )
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found")
    if req.status != "pending":
        raise HTTPException(status_code=400, detail="Approval request already finalized")

    req.status = payload.decision
    req.reviewed_by_user_id = ctx.user.id
    req.reviewed_at = datetime.now(timezone.utc)
    req.decision_notes = payload.notes

    if req.target_resource == "ai_workflow" and req.target_id:
        wf = db.get(AIWorkflow, uuid.UUID(req.target_id))
        if wf:
            wf.status = "completed" if payload.decision == "approved" else "rejected"

    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action=f"approval.{payload.decision}",
        resource_type="approval_request",
        resource_id=str(req.id),
    )
    db.commit()
    db.refresh(req)
    return req


# --- Tenant-Isolated RAG Knowledge Base ---


@router.get("/knowledge-base")
def list_knowledge_base(
    ctx: TenantContext = Depends(require_permission("knowledge_base:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(KnowledgeBaseEntry).where(KnowledgeBaseEntry.organization_id == ctx.organization_id)
    ).all()


@router.post("/knowledge-base", status_code=status.HTTP_201_CREATED)
def ingest_knowledge_document(
    payload: KnowledgeEntryCreate,
    ctx: TenantContext = Depends(require_permission("knowledge_base:create")),
    db: Session = Depends(get_db),
):
    injected, patterns = detect_prompt_injection(payload.content)
    safe_text = sanitize_untrusted_document_text(payload.content)
    entry = KnowledgeBaseEntry(
        organization_id=ctx.organization_id,
        title=payload.title,
        category=payload.category,
        chunk_text=safe_text,
        version=1,
    )
    db.add(entry)
    if injected:
        record_security_event(
            db,
            organization_id=ctx.organization_id,
            user_id=ctx.user.id,
            event_type="kb_document_injection_sanitized",
            severity="medium",
            source="rag_ingest",
            details={"title": payload.title, "matched_rules": len(patterns)},
        )
    db.commit()
    db.refresh(entry)
    return entry


# --- Experimental Computer Vision Medical Imaging Intake ---


@router.post("/vision/analyze")
async def analyze_medical_image_experimental(
    image_type: str = Form("xray"),
    file: UploadFile = File(...),
    ctx: TenantContext = Depends(require_permission("ai_workflows:create")),
    db: Session = Depends(get_db),
):
    allowed_types = {"image/png", "image/jpeg", "application/pdf"}
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail="Unsupported file MIME type. Allowed: PNG, JPEG, PDF.")
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File exceeds 10 MB safety limit.")

    sha256 = hashlib.sha256(content).hexdigest()
    doc = Document(
        organization_id=ctx.organization_id,
        document_type=f"medical_image_{image_type}",
        object_key=f"private/{ctx.organization_id}/{uuid.uuid4().hex}_{file.filename}",
        sha256_hash=sha256,
        metadata_json={"content_type": file.content_type, "size_bytes": len(content), "experimental_cv": True},
        status="pending_clinician_review",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return {
        "document_id": str(doc.id),
        "sha256": sha256,
        "experimental_notice": "EXPERIMENTAL MODULE: Not clinically validated for autonomous diagnosis. Clinician review mandatory.",
        "model_version": "careflow-cv-intake-v0.1-experimental",
        "confidence_score": 0.0,
        "review_status": doc.status,
    }
