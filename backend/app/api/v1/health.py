"""Health check router for API v1."""

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service readiness and configured Groq model identifiers."""
    return HealthResponse(
        status="ok",
        service="support-platform-api",
        triage_model=settings.groq_triage_model,
        diagnosis_model=settings.groq_diagnosis_model,
    )
