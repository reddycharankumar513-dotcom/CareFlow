from fastapi import APIRouter

from app.api.v1 import ai, assistant, auth, automation, critical_care, ecosystem, erp, finance, organizations

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(erp.router)
api_router.include_router(critical_care.router)
api_router.include_router(ecosystem.router)
api_router.include_router(finance.router)
api_router.include_router(ai.router)
api_router.include_router(automation.router)

api_router.include_router(assistant.router)

from app.api.v1 import operations

api_router.include_router(operations.router)
