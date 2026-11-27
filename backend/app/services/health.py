"""
Health-check business logic.
"""

from app.schemas.health import HealthResponse, RootResponse
from app.utils.config import settings


def get_root_info() -> RootResponse:
    """Welcome payload for the root endpoint."""
    return RootResponse(
        message="Welcome to CareerPilot API",
        app=settings.APP_NAME,
        version=settings.APP_VERSION,
        docs="/docs",
    )


def get_health_status() -> HealthResponse:
    """Simple health status for monitoring / frontend checks."""
    return HealthResponse(
        status="ok",
        app=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
    )
