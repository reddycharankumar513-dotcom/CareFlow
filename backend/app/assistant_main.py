"""Independent assistant process sharing CareFlow identity and database.
Run: uvicorn app.assistant_main:app --port 8001
"""

import sys
from pathlib import Path

# Allow execution from backend/ without relying on the integrated API import order.
_careflow_root = str(Path(__file__).resolve().parents[2])
if _careflow_root not in sys.path:
    sys.path.insert(0, _careflow_root)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import assistant, auth
from app.core.config import get_settings

# Main initializes the shared package imports and owns the DB lifespan.
from app.main import lifespan
from app.middleware.security_headers import RateLimitMiddleware, SecurityHeadersMiddleware

settings = get_settings()
app = FastAPI(title="CareFlow Assistant Service", version="1.0.0", lifespan=lifespan)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RateLimitMiddleware, max_requests_per_minute=120)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Organization-Id"],
)
app.include_router(auth.router, prefix="/api/v1")
app.include_router(assistant.router, prefix="/api/v1")
