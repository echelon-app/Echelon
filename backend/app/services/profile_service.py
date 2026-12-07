"""Profile workflows: parse a resume for review, and save a profile.

Orchestrates gemini_service (parsing), profile_normalizer (standard spelling) and
postgres_service (storage) so routes stay thin.
"""

from app.models.student import ParsedResume, StudentProfile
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


def save_profile(uid: str, profile: StudentProfile) -> StudentProfile:
    """Standardize and store the student's profile; returns what was stored."""
    normalized = profile_normalizer.normalize_profile(profile)
    postgres_service.save_student_profile(uid, normalized)
    return normalized
