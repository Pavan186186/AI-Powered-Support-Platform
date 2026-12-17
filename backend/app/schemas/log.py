"""Pydantic v2 schemas for standard JSON application logs."""

from datetime import datetime, timezone
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


ALLOWED_LOG_LEVELS: frozenset[str] = frozenset({"DEBUG", "INFO", "WARN", "ERROR", "FATAL"})


class LogCreate(BaseModel):
    """One standard JSON application log."""

    timestamp: datetime
    level: str
    service: str = Field(min_length=1, max_length=100)
    error_code: str | None = Field(default=None, max_length=100)
    message: str = Field(min_length=1)
    stack_trace: str | None = None

    @field_validator("timestamp")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        """Store every timestamp in UTC."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include a timezone")
        return value.astimezone(timezone.utc)

    @field_validator("level")
    @classmethod
    def check_level(cls, value: str) -> str:
        """Keep the log level inside the six-field contract."""
        cleaned = value.strip().upper()
        if cleaned not in ALLOWED_LOG_LEVELS:
            raise ValueError("level must be DEBUG, INFO, WARN, ERROR, or FATAL")
        return cleaned

    @field_validator("service", "message")
    @classmethod
    def strip_required(cls, value: str) -> str:
        """Reject blank service names and messages."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must not be empty")
        return cleaned

    @field_validator("error_code", "stack_trace")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        """Store an empty optional string as null."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class LogBatchCreate(BaseModel):
    """Batch of logs attached to one ticket."""

    logs: list[LogCreate] = Field(min_length=1)


class LogRead(BaseModel):
    """Log row returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_id: uuid.UUID | None
    timestamp: datetime
    level: str
    service: str
    error_code: str | None
    message: str
    stack_trace: str | None
    created_at: datetime


class LogListResponse(BaseModel):
    """Logs attached to a ticket."""

    logs: list[LogRead]


class LogSearchResult(BaseModel):
    """One error log ranked by similarity to a ticket."""

    log_id: uuid.UUID
    level: str
    service: str
    message: str
    error_code: str | None = None
    stack_trace: str | None = None
    similarity_score: float
