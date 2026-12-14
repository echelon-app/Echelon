"""Tests for the pure career-track taxonomy helpers."""

from app.models.opportunity import CareerTrackAffinity
from app.services import career_taxonomy


def test_keeps_original_tech_track_ids():
    """Stored listings and student preferences use these IDs, so they must stay."""
    for track in [
        "software_engineering", "ai_ml", "data_science", "data_engineering", "cybersecurity",
        "systems_infrastructure", "cloud_devops", "embedded_firmware", "computer_hardware",
        "robotics_autonomy", "mobile_frontend", "backend_platform", "quant_fintech", "research",
    ]:
        assert track in career_taxonomy.CAREER_TRACKS


def test_covers_non_tech_fields():
    for track in ["accounting_audit", "marketing_communications", "life_sciences", "education_teaching",
                  "government_policy", "healthcare_clinical", "design_arts", "agriculture_food"]:
        assert track in career_taxonomy.CAREER_TRACKS


def test_track_ids_are_snake_case():
    for track in career_taxonomy.CAREER_TRACKS:
        assert track == track.lower() and " " not in track and "-" not in track


def test_clean_tracks_merges_repeats_drops_unknown_and_zero():
    tracks = [
        CareerTrackAffinity(track="finance_banking", weight=0.3),
        CareerTrackAffinity(track=" Finance_Banking ", weight=0.3),
        CareerTrackAffinity(track="accounting_audit", weight=0.4),
        CareerTrackAffinity(track="astrology", weight=0.5),
        CareerTrackAffinity(track="law_legal", weight=0.0),
    ]
    assert [(t.track, t.weight) for t in career_taxonomy.clean_tracks(tracks)] == [
        ("finance_banking", 0.6),
        ("accounting_audit", 0.4),
    ]


def test_clean_tracks_empty_when_nothing_known():
    assert career_taxonomy.clean_tracks([CareerTrackAffinity(track="astrology", weight=1.0)]) == []


def test_clean_tag_normalizes_and_rejects_unknown():
    types = career_taxonomy.OPPORTUNITY_TYPES
    assert career_taxonomy.clean_tag(" Internship ", types) == "internship"
    assert career_taxonomy.clean_tag("Co-op", types) == "co-op"
    assert career_taxonomy.clean_tag("co op", types) == "co-op"
    assert career_taxonomy.clean_tag("gig", types) is None
    assert career_taxonomy.clean_tag(None, types) is None
    assert career_taxonomy.clean_tag("Entry Level", career_taxonomy.LEVELS) == "entry_level"


def test_role_type_choices_cover_every_opportunity_type_once():
    covered = [t for types in career_taxonomy.ROLE_TYPE_CHOICES.values() for t in types]
    assert sorted(covered) == sorted(career_taxonomy.OPPORTUNITY_TYPES)


def test_allowed_types():
    assert career_taxonomy.allowed_types([]) is None
    assert career_taxonomy.allowed_types(["Software Internship"]) is None
    assert career_taxonomy.allowed_types(["internship", "funding"]) == {
        "internship", "co-op", "scholarship", "fellowship", "grant"
    }


def test_allowed_levels():
    levels = career_taxonomy.allowed_levels
    assert levels(2029, False, 2026) == {"student"}
    assert levels(2027, False, 2026) == {"student", "entry_level"}
    assert levels(2026, False, 2026) == {"student", "entry_level"}
    assert levels(None, False, 2026) == {"student", "entry_level"}
    assert levels(2029, True, 2026) == {"student", "entry_level", "experienced"}
