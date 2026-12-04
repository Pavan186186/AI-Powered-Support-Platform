"""Pydantic v2 schema for the health check endpoint."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Service health response payload."""

    status: str
    service: str
    triage_model: str
    diagnosis_model: str
