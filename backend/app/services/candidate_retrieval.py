"""Candidate Retrieval System.

Pulls active opportunities and scores them with deterministic heuristics (career-track
affinity, skill overlap, interest overlap, eligibility). The scores and the matches behind
them are kept, so the feed can be ranked and explained without Gemini.
"""

from dataclasses import dataclass, field
from datetime import datetime

from app.models.opportunity import Opportunity
from app.models.recommendation import CareerPreferences
from app.models.student import StudentProfile
from app.services import postgres_service
from app.services.eligibility_engine import INELIGIBLE, evaluate_eligibility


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
) -> list[ScoredCandidate]:
    """Score active, unexpired, not-ineligible opportunities; best first, newest first on ties."""

    if all_opportunities is None:
        all_opportunities = postgres_service.get_active_opportunities()

    scored_candidates: list[ScoredCandidate] = []

    # Heuristic weights
    TRACK_WEIGHT = 5.0
    SKILL_WEIGHT = 1.0
    INTEREST_WEIGHT = 0.5

    student_skills = set([s.lower() for s in profile.skills])
    student_interests = set([i.lower() for i in profile.interests])

    # Map preferred tracks
    preferred_tracks = set([ct.track for ct in preferences.career_tracks])

    for opp in all_opportunities:
        if is_deadline_expired(opp.deadline):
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
            )
        )

    # Best score first; among equal scores, most recently seen listings first.
    scored_candidates.sort(
        key=lambda c: (
            c.score,
            c.opportunity.first_seen_at.timestamp() if c.opportunity.first_seen_at else 0.0,
        ),
        reverse=True,
    )
    return scored_candidates[:limit]


def _unique(values: list[str]) -> list[str]:
    """De-duplicate case-insensitively, keeping the first spelling and the original order."""
    seen: set[str] = set()
    result: list[str] = []
    for v in values:
        if v.lower() not in seen:
            seen.add(v.lower())
            result.append(v)
    return result
