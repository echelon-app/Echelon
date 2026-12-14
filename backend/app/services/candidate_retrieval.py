"""Candidate Retrieval System.

Pulls active opportunities, drops those the student's work-mode and location preferences rule
out (``feed_filters``), and scores the rest with deterministic heuristics (career-track
affinity, skill overlap, interest overlap, eligibility, preferred city). The scores and the matches behind
them are kept, so the feed can be ranked and explained without Gemini.
"""

import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from app.models.opportunity import Opportunity
from app.models.recommendation import CareerPreferences
from app.models.student import StudentProfile
from app.services import matching, postgres_service
from app.services.feed_filters import FeedFilter
from app.services.eligibility_engine import INELIGIBLE, evaluate_eligibility

logger = logging.getLogger(__name__)

# With vectors, the heuristic only nudges similarity: each point adds 0.01, capped at 0.05,
# so explicit track/skill/interest matches break near-ties without overriding similarity.
HEURISTIC_NUDGE_PER_POINT = 0.01
HEURISTIC_NUDGE_CAP = 0.05


def is_deadline_expired(deadline: str | None) -> bool:
    """Conservatively check if a deadline has expired."""
    if not deadline:
        return False

    try:
        from dateutil.parser import parse
        dt = parse(deadline, fuzzy=True).date()
        return dt < datetime.now().date()
    except Exception:
        return False


@dataclass
class ScoredCandidate:
    """An opportunity with its heuristic score and the profile matches that produced it."""

    opportunity: Opportunity
    score: float
    eligibility_status: str
    matched_tracks: list[str] = field(default_factory=list)
    matched_skills: list[str] = field(default_factory=list)
    matched_interests: list[str] = field(default_factory=list)
    # Cosine similarity between the student's and the listing's embeddings (None when unavailable).
    similarity: float | None = None

    @property
    def match_value(self) -> float | None:
        """Similarity plus a small heuristic nudge; what vector ranking sorts on."""
        if self.similarity is None:
            return None
        return self.similarity + min(self.score * HEURISTIC_NUDGE_PER_POINT, HEURISTIC_NUDGE_CAP)


def get_top_candidates(
    profile: StudentProfile,
    preferences: CareerPreferences,
    all_opportunities: list[Opportunity] = None,
    limit: int = 40,
) -> list[Opportunity]:
    """Return the top-scoring opportunities (see ``score_candidates``)."""
    return [c.opportunity for c in score_candidates(profile, preferences, all_opportunities, limit)]


def score_candidates(
    profile: StudentProfile,
    preferences: CareerPreferences,
    all_opportunities: list[Opportunity] = None,
    limit: int = 40,
    similarities: dict[str, float] | None = None,
    exclude_ids: set[str] | None = None,
) -> list[ScoredCandidate]:
    """Score active, unexpired, not-ineligible opportunities the student's work-mode and
    location preferences allow; best first, newest first on ties.

    With ``similarities`` (listing id -> cosine similarity to the student), listings are ranked
    by ``match_value``; listings without an embedding come after them, by heuristic score.
    Listings in ``exclude_ids`` (e.g. already swiped) are skipped.
    """

    if all_opportunities is None:
        all_opportunities = postgres_service.get_active_opportunities(exclude_ids=exclude_ids)

    scored_candidates: list[ScoredCandidate] = []

    # Heuristic weights
    TRACK_WEIGHT = 5.0
    SKILL_WEIGHT = 1.0
    INTEREST_WEIGHT = 0.5
    CITY_WEIGHT = 2.0

    feed_filter = FeedFilter.from_preferences(preferences, profile)

    student_skills = set([s.lower() for s in profile.skills])
    student_interests = set([i.lower() for i in profile.interests])

    # Map preferred tracks
    preferred_tracks = set([ct.track for ct in preferences.career_tracks])

    for opp in all_opportunities:
        if exclude_ids and opp.id in exclude_ids:
            continue
        if is_deadline_expired(opp.deadline):
            continue
        if not feed_filter.allows(opp):
            continue

        # 1. Hard Filter via Eligibility Engine
        status, notes = evaluate_eligibility(profile, opp)
        if status == INELIGIBLE:
            continue

        # 2. Heuristic Scoring
        score = 0.0

        # Track Overlap
        opp_tracks = [ct.track for ct in opp.career_tracks]
        matched_tracks = [t for t in opp_tracks if t in preferred_tracks]
        for t in opp_tracks:
            if t in preferred_tracks:
                # Add score proportional to the opportunity's affinity weight if available
                # (Assuming weights are 0-1)
                affinity = next(
                    (ct.weight for ct in opp.career_tracks if ct.track == t), 0.5
                )
                score += TRACK_WEIGHT * affinity

        # Skills Overlap (keep the opportunity's own spelling for display)
        matched_skills = _unique([s for s in opp.skills if s.lower() in student_skills])
        score += len(matched_skills) * SKILL_WEIGHT

        # Interests Overlap
        matched_interests = _unique([i for i in opp.interests if i.lower() in student_interests])
        score += len(matched_interests) * INTEREST_WEIGHT

        # A city the student picked ranks above the rest of its state
        if feed_filter.city_match(opp):
            score += CITY_WEIGHT

        # Give a slight boost if eligibility is strictly ELIGIBLE rather than UNKNOWN
        if status == "ELIGIBLE":
            score += 1.0

        scored_candidates.append(
            ScoredCandidate(
                opportunity=opp,
                score=score,
                eligibility_status=status,
                matched_tracks=matched_tracks,
                matched_skills=matched_skills,
                matched_interests=matched_interests,
                similarity=similarities.get(opp.id) if similarities else None,
            )
        )

    # Embedded listings by match value, then the rest by heuristic score; newest first on ties.
    scored_candidates.sort(
        key=lambda c: (
            c.similarity is not None,
            c.match_value if c.similarity is not None else c.score,
            c.opportunity.first_seen_at.timestamp() if c.opportunity.first_seen_at else 0.0,
        ),
        reverse=True,
    )
    return scored_candidates[:limit]


# ---------------------------------------------------------------------------
# Listing embeddings, cached in memory
# ---------------------------------------------------------------------------


class _ListingVectors:
    """All active listing embeddings as one matrix, reloaded only when the stored set changes.

    A feed load checks a cheap version query instead of pulling thousands of vectors each time.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._version: tuple | None = None
        self._ids: list[str] = []
        self._matrix = np.zeros((0, 0), dtype=np.float32)

    def get(self, model: str) -> tuple[list[str], np.ndarray]:
        version = (model, *postgres_service.get_opportunity_embeddings_version(model))
        with self._lock:
            if version != self._version:
                rows = postgres_service.get_active_opportunity_embeddings(model)
                self._ids = [opp_id for opp_id, _ in rows]
                self._matrix = (
                    matching.normalize(np.array([v for _, v in rows], dtype=np.float32))
                    if rows
                    else np.zeros((0, 0), dtype=np.float32)
                )
                self._version = version
            return self._ids, self._matrix

    def clear(self) -> None:
        with self._lock:
            self._version = None


_listing_vectors = _ListingVectors()


def listing_similarities(student_vector: list[float], model: str) -> dict[str, float]:
    """Cosine similarity between the student and every embedded active listing."""
    ids, matrix = _listing_vectors.get(model)
    if not ids:
        return {}
    query = matching.normalize(np.asarray(student_vector, dtype=np.float32))
    if matrix.shape[1] != query.shape[0]:
        logger.warning("Embedding size mismatch: listings %d, student %d", matrix.shape[1], query.shape[0])
        return {}
    return dict(zip(ids, (matrix @ query).tolist()))


def _unique(values: list[str]) -> list[str]:
    """De-duplicate case-insensitively, keeping the first spelling and the original order."""
    seen: set[str] = set()
    result: list[str] = []
    for v in values:
        if v.lower() not in seen:
            seen.add(v.lower())
            result.append(v)
    return result
