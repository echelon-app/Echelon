"""Suggestions for onboarding fields (skills, VT majors and minors)."""

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_user
from app.schemas.responses import VocabResponse, VocabSuggestion
from app.services import vocab_service
from app.services.vocab_service import VocabKind

router = APIRouter(prefix="/api/vocab", tags=["vocab"])


@router.get("/{kind}", response_model=VocabResponse)
def get_suggestions(
    kind: VocabKind,
    q: str = Query(..., min_length=1, max_length=80, description="What the student has typed"),
    limit: int = Query(8, ge=1, le=20),
    current_user: dict = Depends(get_current_user),
) -> VocabResponse:
    """Ranked suggestions for ``q``; ``exact`` is the standard name when ``q`` is recognized."""
    return VocabResponse(
        kind=kind,
        query=q,
        exact=vocab_service.exact_match(kind, q),
        suggestions=[
            VocabSuggestion(value=value, match=match)
            for value, match in vocab_service.suggest(kind, q, limit)
        ],
    )
