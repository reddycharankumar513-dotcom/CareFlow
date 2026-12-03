from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.middleware.security_headers import RateLimitMiddleware, SecurityHeadersMiddleware
from app.services.seed import ensure_seed_data

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    import app.models  # noqa: F401

    # Vercel instances use an externally migrated persistent database. No DDL or demo seeding at cold start.
    if not settings.hosted_vercel:
        Base.metadata.create_all(bind=engine)
        if settings.APP_ENV != "production":
            with SessionLocal() as db:
                ensure_seed_data(db)
    yield


app = FastAPI(
    title="CareFlow Healthcare Automation Platform API",
    description=(
        "Multi-tenant SaaS API for hospital ERP, critical care, pharmacy, diagnostics, "
        "billing, and LangGraph clinical/operational AI automation."
    ),
    version="1.0.0",
    openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RateLimitMiddleware, max_requests_per_minute=240)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["Health"])
def health_check():
    db_ok = False
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
        db_ok = True
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "database": "connected" if db_ok else "unavailable",
    }
