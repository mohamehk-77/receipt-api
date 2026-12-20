"""Pydantic schemas for request validation and response serialization."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response payload for the service health endpoint."""

    status: str
    database: str
