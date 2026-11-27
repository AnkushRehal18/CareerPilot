"""
Health and root API routes.
"""

from fastapi import APIRouter

from app.schemas.health import HealthResponse, RootResponse
from app.services import health as health_service

router = APIRouter(tags=["Health"])


@router.get("/", response_model=RootResponse)
def root() -> RootResponse:
    """Root endpoint — confirms the API is running."""
    return health_service.get_root_info()


@router.get("/api/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Health-check endpoint for monitoring and frontend readiness."""
    return health_service.get_health_status()
