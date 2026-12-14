"""Master orchestrator for the recommendation engine."""

import logging
import math

from app.core.config import settings
from app.models.opportunity import Opportunity
from app.models.recommendation import (
    CareerPreferences,
    RecommendationResponseItem,
    RecommendationsResponse,
)
from app.models.student import StudentProfile
from app.services import candidate_retrieval, career_taxonomy, gemini_service, matching, postgres_service
from app.services.candidate_retrieval import ScoredCandidate
from app.services.eligibility_engine import evaluate_eligibility

logger = logging.getLogger(__name__)


class RecommendationServiceError(Exception):
    pass


class StudentProfileNotFoundError(RecommendationServiceError):
    pass


def get_recommendations(uid: str, limit: int = 10) -> RecommendationsResponse:
    """End-to-end recommendation workflow."""

    # 1. Load context
    profile = postgres_service.get_student_profile(uid)
    if not profile:
        raise StudentProfileNotFoundError(
            "Student profile not found. Please complete onboarding first."
        )

    preferences = postgres_service.get_career_preferences(uid)
    if not preferences:
        # Default empty preferences if none exist yet
        preferences = CareerPreferences()

    # 2. Retrieval: filter, then rank by embedding similarity when available, else by heuristic.
    # 30 candidates leaves room for Gemini to rerank when it's enabled.
    # Never show a listing the student already swiped, so each feed load brings new cards.
    similarities = _listing_similarities(uid, profile)
    candidates = candidate_retrieval.score_candidates(
        profile, preferences, limit=30, similarities=similarities, exclude_ids=_swiped_ids(uid)
    )

    if not candidates:
        return RecommendationsResponse(student_id=uid, opportunities=[])

    # 3. Rank and explain: deterministic by default (no Gemini calls), Gemini when enabled.
    if settings.gemini_rerank_enabled:
        reranked_items = gemini_service.rerank_opportunities(
            profile, preferences, [c.opportunity for c in candidates]
        )
    else:
        reranked_items = [explain_candidate(c) for c in candidates]

    # 4. Attach eligibility notes explicitly
    for item in reranked_items:
        status, notes = evaluate_eligibility(profile, item.opportunity)
        item.eligibility_status = status
        item.eligibility_notes = notes

    # Apply hard limit after reranking
    final_items = reranked_items[:limit]

    return RecommendationsResponse(student_id=uid, opportunities=final_items)


# ---------------------------------------------------------------------------
# Deterministic explanations (used when Gemini reranking is off)
# ---------------------------------------------------------------------------

# Maps the unbounded heuristic score onto 0-100 for the "N% match" badge. Monotonic, so the
# displayed order matches the ranking: score 1 -> 22, 3 -> 53, 5 -> 71, 8 -> 86.
_SCORE_SCALE = 4.0
_MAX_DISPLAY_SCORE = 97
_MAX_LISTED = 3


def display_score(raw_score: float) -> int:
    # Capped like the vector badge (matching.SCORE_ANCHORS): no score claims a perfect fit.
    return min(round(100 * (1 - math.exp(-max(raw_score, 0.0) / _SCORE_SCALE))), _MAX_DISPLAY_SCORE)


def _swiped_ids(uid: str) -> set[str]:
    """Listings the student already swiped; on failure, none (the app also hides swiped cards)."""
    try:
        return postgres_service.get_swiped_opportunity_ids(uid)
    except Exception as exc:
        logger.warning("Could not load swipes for %s; not excluding any: %s", uid, exc)
        return set()


def _listing_similarities(uid: str, profile: StudentProfile) -> dict[str, float] | None:
    """Similarity of each embedded listing to the student, or None to fall back to the heuristic.

    The student's embedding is reused while their profile text is unchanged, so a feed load
    makes a Gemini call only the first time after the profile changes. Any failure falls back.
    """
    text = matching.profile_text(profile)
    if not text:
        return None
    model = gemini_service.EMBEDDING_MODEL
    try:
        current_hash = matching.text_hash(text)
        stored = postgres_service.get_student_embedding(uid, model)
        if stored is not None and stored[1] == current_hash:
            vector = stored[0]
        else:
            vector = gemini_service.embed_texts([text], gemini_service.EMBED_TASK_QUERY)[0]
            postgres_service.save_student_embedding(uid, vector, model, current_hash)
        return candidate_retrieval.listing_similarities(vector, model) or None
    except Exception as exc:
        logger.warning("Vector matching unavailable for %s, using heuristic ranking: %s", uid, exc)
        return None


def _humanize_track(track: str) -> str:
    return track.replace("_", " ")


def _listed(values: list[str]) -> str:
    return ", ".join(values[:_MAX_LISTED])


def _closely_related_reason(opp: Opportunity) -> str:
    """A strong semantic match with no explicit overlap: name the listing's main career track."""
    if not opp.career_tracks:
        return "Closely related to your background and interests."
    track = max(opp.career_tracks, key=lambda ct: ct.weight).track
    field = career_taxonomy.CAREER_TRACKS.get(track) or _humanize_track(track)
    return f"Closely related to your background: {field}."


def explain_candidate(candidate: ScoredCandidate) -> RecommendationResponseItem:
    """Build a feed item from real profile matches only; never invents reasons."""
    opp = candidate.opportunity
    reasons: list[str] = []
    traits: list[str] = []
    if candidate.matched_tracks:
        traits.append("career_tracks")
        reasons.append(
            f"Fits your career focus: {_listed([_humanize_track(t) for t in candidate.matched_tracks])}."
        )
    if candidate.matched_skills:
        traits.append("skills")
        reasons.append(f"Uses your skills: {_listed(candidate.matched_skills)}.")
    if candidate.matched_interests:
        traits.append("interests")
        reasons.append(f"Matches your interests: {_listed(candidate.matched_interests)}.")
    similar = (
        candidate.similarity is not None
        and candidate.similarity >= matching.STRONG_SIMILARITY
    )
    if not reasons and similar:
        reasons.append(_closely_related_reason(opp))
    if not reasons:
        reasons.append(f"Open {opp.opportunity_type} at {opp.organization}.")

    matched = {s.lower() for s in candidate.matched_skills}
    gaps = [s for s in opp.skills if s.lower() not in matched][:_MAX_LISTED]

    return RecommendationResponseItem(
        opportunity=opp,
        score=(
            matching.similarity_to_score(candidate.match_value)
            if candidate.match_value is not None
            else display_score(candidate.score)
        ),
        match_reason=" ".join(reasons),
        matched_traits=traits,
        gaps=gaps,
        career_track_fit=candidate.matched_tracks,
        eligibility_status=candidate.eligibility_status,
    )
