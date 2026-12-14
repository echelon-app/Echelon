"""Profile workflows: parse a resume for review, save a profile, and read it back.

Orchestrates gemini_service (parsing), profile_normalizer (standard spelling) and
postgres_service (storage) so routes stay thin.
"""

from app.models.recommendation import CareerPreferences
from app.models.student import ParsedResume, ProfileResponse, StudentProfile
from app.services import gemini_service, postgres_service, profile_normalizer

MAX_RESUME_BYTES = 10 * 1024 * 1024


class ResumeTooLargeError(ValueError):
    pass


def parse_resume_for_review(
    pdf_bytes: bytes, bio: str | None = None, interests: str | None = None
) -> ParsedResume:
    """Parse and standardize a resume. Nothing is saved: the student reviews it first."""
    if len(pdf_bytes) > MAX_RESUME_BYTES:
        raise ResumeTooLargeError("Resume must be 10 MB or smaller.")
    parsed = gemini_service.parse_resume(pdf_bytes=pdf_bytes, bio=bio, interests=interests)
    return profile_normalizer.normalize_profile(parsed)


def _response(profile: StudentProfile, prefs: CareerPreferences) -> ProfileResponse:
    return ProfileResponse(
        **profile.model_dump(),
        work_mode_preferences=prefs.work_modes,
        location_preferences=prefs.preferred_locations,
        role_type_preferences=prefs.preferred_role_types,
        include_above_level=prefs.include_above_level,
    )


def get_profile(uid: str) -> ProfileResponse | None:
    """The student's profile with their feed preferences, or ``None`` if they have no profile."""
    profile = postgres_service.get_student_profile(uid)
    if profile is None:
        return None
    prefs = postgres_service.get_career_preferences(uid) or CareerPreferences()
    return _response(profile, prefs)


def save_profile(
    uid: str,
    profile: StudentProfile,
    work_modes: list[str] | None = None,
    locations: list[str] | None = None,
    role_types: list[str] | None = None,
    include_above_level: bool | None = None,
) -> ProfileResponse:
    """Standardize and store the profile, and the feed preferences that are given.

    ``None`` keeps the stored preference; other preferences (career tracks, agent-learned
    fields) are kept as they are. Returns what was stored.
    """
    normalized = profile_normalizer.normalize_profile(profile)
    postgres_service.save_student_profile(uid, normalized)

    prefs = postgres_service.get_career_preferences(uid) or CareerPreferences()
    updates: dict[str, list[str] | bool] = {}
    if work_modes is not None:
        updates["work_modes"] = list(dict.fromkeys(work_modes))
    if locations is not None:
        updates["preferred_locations"] = profile_normalizer.normalize_locations(locations)
    if role_types is not None:
        updates["preferred_role_types"] = list(dict.fromkeys(role_types))
    if include_above_level is not None:
        updates["include_above_level"] = include_above_level
    if updates:
        prefs = prefs.model_copy(update=updates)
        postgres_service.save_career_preferences(uid, prefs)
    return _response(normalized, prefs)
