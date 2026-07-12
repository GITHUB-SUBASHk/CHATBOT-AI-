"""API routes aggregation."""

from fastapi import APIRouter

from app.api.routes.chat import router as chat_router
from app.api.routes.documents import router as documents_router
from app.api.routes.health import router as health_router
from app.api.routes.sync import router as sync_router

# Main API router
api_router = APIRouter()

# Include all sub-routers
api_router.include_router(health_router)
api_router.include_router(chat_router)
api_router.include_router(sync_router)
api_router.include_router(documents_router)
