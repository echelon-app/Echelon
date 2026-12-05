"""Smoke-test route for Postgres connectivity (unauthenticated, like /test/gemini)."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.services.postgres_service import PostgresServiceError, check_connection

router = APIRouter(prefix="/test", tags=["test"])


class PostgresTestResponse(BaseModel):
    status: str
    provider: str
    detail: str


@router.get("/postgres", response_model=PostgresTestResponse)
def test_postgres() -> PostgresTestResponse:
    """Verify the API can reach Postgres; reports the server version."""
    try:
        version = check_connection()
        return PostgresTestResponse(status="ok", provider="postgres", detail=f"server {version}")
    except PostgresServiceError as exc:
        return PostgresTestResponse(status="error", provider="postgres", detail=str(exc))
