"""
CareerPilot FastAPI application entry point.

Run with:
    uvicorn app.main:app --reload
from the backend/ directory.
"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.models.database import init_db
from app.routes.health import router as health_router
from app.routes.jobs import router as jobs_router
from app.routes.profile import router as profile_router
from app.routes.resume import router as resume_router
from app.utils.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered job application assistant API",
)

# Allow the Next.js frontend to call this API during development
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register route modules
app.include_router(health_router)
app.include_router(jobs_router)
app.include_router(resume_router)
app.include_router(profile_router)


@app.on_event("startup")
def on_startup() -> None:
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    settings.RESUME_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    logger.info(
        "CareerPilot started (env=%s, frontend=%s)",
        settings.ENVIRONMENT,
        settings.FRONTEND_URL,
    )
