from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.models.recommendation import RecommendationsResponse
from app.models.swipe import Application


class HealthResponse(BaseModel):
    status: str


class ServiceTestResponse(BaseModel):
    service: str
    status: str
    message: str
    details: dict | None = None


class SwipeResponse(BaseModel):
    id: str
    student_id: str
    opportunity_id: str
    direction: str
    created_at: datetime


class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None


from app.models.opportunity import Opportunity

class SavedOpportunitiesResponse(BaseModel):
    student_id: str
    opportunities: list[Opportunity]
    # Which of these the student has applied to; the rest are "Not applied".
    applications: list[Application] = []


class SavedOpportunityResponse(BaseModel):
    student_id: str
    opportunity_id: str


class StatusResponse(BaseModel):
    status: str

__all__ = [
    "HealthResponse",
    "ServiceTestResponse",
    "SwipeResponse",
    "ErrorResponse",
    "RecommendationsResponse",
    "SavedOpportunitiesResponse",
    "SavedOpportunityResponse",
    "StatusResponse",
]


class VocabSuggestion(BaseModel):
    value: str
    match: Literal["exact", "prefix", "variant", "word", "contains", "fuzzy"]


class VocabResponse(BaseModel):
    """Suggestions for an onboarding field. ``exact`` is set when the query is a recognized entry."""

    kind: Literal["skills", "majors", "minors"]
    query: str
    exact: str | None = None
    suggestions: list[VocabSuggestion]
