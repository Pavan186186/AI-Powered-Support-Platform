"""Pydantic v2 schemas for Groq triage, diagnosis, and stored investigations."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field


class TriageResult(BaseModel):
    """JSON object returned by the small triage model."""

    severity: str = Field(min_length=1)
    suspected_service: str | None = None
    hypothesis: str = Field(min_length=1)


class RemediationStep(BaseModel):
    """One ordered action in a diagnosis."""

    order: int = Field(ge=1)
    action: str = Field(min_length=1)


class DiagnosisResult(BaseModel):
    """JSON object returned by the diagnosis model."""

    root_cause: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    remediation_steps: list[RemediationStep] = Field(default_factory=list)
    customer_response: str = Field(min_length=1)
    cited_log_ids: list[uuid.UUID] = Field(default_factory=list)
    cited_kb_ids: list[uuid.UUID] = Field(default_factory=list)


class InvestigationRead(BaseModel):
    """Investigation row returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_id: uuid.UUID
    status: str
    triage_model: str
    diagnosis_model: str
    triage_result: dict | None = None
    root_cause: str | None = None
    summary: str | None = None
    confidence: float | None = None
    remediation_steps: list[dict] | None = None
    customer_response: str | None = None
    matched_log_ids: list[uuid.UUID] = Field(default_factory=list)
    matched_kb_ids: list[uuid.UUID] = Field(default_factory=list)
    error_message: str | None = None
    latency_ms: int | None = None
    created_at: datetime
