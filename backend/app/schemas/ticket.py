"""Pydantic v2 schemas for support tickets."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TicketCreate(BaseModel):
    """Payload for creating a support ticket."""

    title: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1)
    status: str = Field(default="open", pattern="^(open|investigating|resolved|closed)$")
    priority: str = Field(default="medium", pattern="^(low|medium|high|critical)$")
    service: str | None = Field(default=None, max_length=100)
    customer_email: EmailStr | None = None


class TicketRead(BaseModel):
    """Ticket returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str
    status: str
    priority: str
    service: str | None
    customer_email: str | None
    created_at: datetime
    updated_at: datetime


class TicketListResponse(BaseModel):
    """Page of tickets matching the list filters."""

    tickets: list[TicketRead]
