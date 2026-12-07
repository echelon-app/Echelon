"""Vector matching helpers: what text gets embedded, its fingerprint, and similarity scoring.

Pure logic (no provider calls), like ``eligibility_engine``. Embeddings come from
``gemini_service.embed_texts``; storage is in ``postgres_service``.
"""

import hashlib

import numpy as np

from app.models.opportunity import Opportunity
from app.models.student import StudentProfile

# Cosine similarity of unit vectors from gemini-embedding-001 lands roughly in 0.50-0.70 for
# student/listing pairs (offline check, 2026-12-06: median ~0.55, best tech matches 0.64-0.68,
# best matches for majors with no fitting listings ~0.60-0.63). Map that band onto 0-100.
SIMILARITY_FLOOR = 0.50
SIMILARITY_CEILING = 0.70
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
    """Map cosine similarity onto the 0-100 "% match" badge (monotonic, clamped)."""
    fraction = (similarity - SIMILARITY_FLOOR) / (SIMILARITY_CEILING - SIMILARITY_FLOOR)
    return int(round(100 * min(max(fraction, 0.0), 1.0)))


def normalize(vectors: np.ndarray) -> np.ndarray:
    """Scale rows to unit length so a dot product is cosine similarity (zero rows stay zero)."""
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.where(norms == 0, 1.0, norms)
