import re
import uuid
from typing import Any, Dict, List

from ai_engine.guardrails.safety import detect_prompt_injection, sanitize_untrusted_document_text
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finance_ai import KnowledgeBaseEntry


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-zA-Z0-9\u0C00-\u0C7F\u0900-\u097F]{2,}", text.lower()))


def query_tenant_knowledge_base(
    db: Session,
    organization_id: uuid.UUID,
    query: str,
    top_k: int = 3,
) -> List[Dict[str, Any]]:
    """
    Tenant-isolated RAG retrieval over knowledge_base.
    Treats stored chunks as untrusted data and sanitizes injection attempts.
    """
    entries = db.scalars(
        select(KnowledgeBaseEntry).where(
            KnowledgeBaseEntry.organization_id == organization_id,
            KnowledgeBaseEntry.status == "active",
        )
    ).all()
    q_tokens = _tokenize(query)
    scored = []
    for entry in entries:
        c_tokens = _tokenize(entry.chunk_text + " " + entry.title)
        overlap = len(q_tokens & c_tokens)
        if overlap > 0 or not q_tokens:
            injected, _ = detect_prompt_injection(entry.chunk_text)
            safe_chunk = sanitize_untrusted_document_text(entry.chunk_text)
            scored.append(
                {
                    "score": overlap,
                    "entry_id": str(entry.id),
                    "title": entry.title,
                    "category": entry.category,
                    "version": entry.version,
                    "excerpt": safe_chunk[:450],
                    "sanitized_injection": injected,
                }
            )
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]
