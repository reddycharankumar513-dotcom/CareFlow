"""Run daily: python -m app.services.assistant_retention. No transcript decryption needed."""

from datetime import datetime, timezone

from sqlalchemy import delete

from app.core.database import SessionLocal
from app.models.finance_ai import AIWorkflow


def purge_expired(db, now=None):
    cutoff = (now or datetime.now(timezone.utc)).isoformat()
    result = db.execute(
        delete(AIWorkflow).where(
            AIWorkflow.intent == "assistant_conversation",
            AIWorkflow.checkpoint_state["expires_at"].as_string() <= cutoff,
        )
    )
    db.commit()
    return result.rowcount


if __name__ == "__main__":
    with SessionLocal() as session:
        print(f"Deleted {purge_expired(session)} expired assistant conversations")
