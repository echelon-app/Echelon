"""Vector matching helpers: what text gets embedded, its fingerprint, and similarity scoring.

Pure logic (no provider calls), like ``eligibility_engine``. Embeddings come from
``gemini_service.embed_texts``; storage is in ``postgres_service``.
"""

import hashlib

import numpy as np

from app.models.opportunity import Opportunity
from app.models.student import StudentProfile

# Cosine similarity of unit vectors from gemini-embedding-001 for student/listing pairs (offline check,
# 2026-12-14, six sample majors against 100 job-board listings): medians 0.52-0.57; real fits 0.62-0.69
# (Accounting Intern 0.686 for an accounting student, Capital Markets Intern 0.645 for finance, Software
# Engineer Intern 0.624 for CS); best listing for a major with no fitting listings under 0.60.
# The "% match" badge maps the ranking value (similarity plus a heuristic nudge of at most 0.05) through
# these anchors, linearly between them. It tops out at 97: an embedding can't promise a perfect fit.
SCORE_ANCHORS: tuple[tuple[float, int], ...] = (
    (0.50, 0),
    (0.55, 25),
    (0.60, 50),
    (0.65, 75),
    (0.70, 90),
    (0.75, 97),
)
# At or above this, a listing is a genuine semantic match worth saying so on the card.
STRONG_SIMILARITY = 0.62

_DESCRIPTION_CHARS = 1500


def opportunity_text(opp: Opportunity) -> str:
    """The text embedded for a listing. Changing it re-embeds every listing (hash changes)."""
    parts = [f"{opp.title} at {opp.organization}.", f"Type: {opp.opportunity_type}."]
    if opp.interests:
        parts.append(f"Category: {', '.join(opp.interests)}.")
    if opp.career_tracks:
        parts.append(
            "Career tracks: " + ", ".join(ct.track.replace("_", " ") for ct in opp.career_tracks) + "."
        )
    if opp.skills:
        parts.append(f"Skills: {', '.join(opp.skills)}.")
    if opp.majors:
        parts.append(f"Majors: {', '.join(opp.majors)}.")
    if opp.location:
        parts.append(f"Location: {opp.location}.")
    if opp.description and opp.description.strip() != opp.title.strip():
        parts.append(opp.description[:_DESCRIPTION_CHARS])
    return " ".join(parts)


def profile_text(profile: StudentProfile) -> str:
    """The text embedded for a student. Empty when the profile has nothing to match on."""
    parts = []
    if profile.major:
        parts.append(f"Student majoring in {profile.major}.")
    if profile.class_year:
        parts.append(f"Class year: {profile.class_year}.")
    for label, values in (
        ("Skills", profile.skills),
        ("Interests", profile.interests),
        ("Coursework", profile.coursework),
    ):
        if values:
            parts.append(f"{label}: {', '.join(values)}.")
    if profile.experience:
        parts.append(f"Experience: {'; '.join(profile.experience)}.")
    if profile.bio:
        parts.append(profile.bio)
    return " ".join(parts)


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def similarity_to_score(similarity: float) -> int:
    """Map a similarity (or ranking value) onto the "% match" badge via ``SCORE_ANCHORS``.

    Monotonic, so the badge order follows the ranking; 0 below the first anchor, 97 above the last.
    """
    (low_x, low_y) = SCORE_ANCHORS[0]
    if similarity <= low_x:
        return low_y
    for high_x, high_y in SCORE_ANCHORS[1:]:
        if similarity <= high_x:
            fraction = (similarity - low_x) / (high_x - low_x)
            return int(round(low_y + fraction * (high_y - low_y)))
        low_x, low_y = high_x, high_y
    return low_y


def normalize(vectors: np.ndarray) -> np.ndarray:
    """Scale rows to unit length so a dot product is cosine similarity (zero rows stay zero)."""
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.where(norms == 0, 1.0, norms)
