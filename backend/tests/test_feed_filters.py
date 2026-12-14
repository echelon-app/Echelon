"""Tests for work-mode and location feed filters."""

from datetime import date

import pytest

from app.models.opportunity import Opportunity
from app.models.recommendation import CareerPreferences
from app.models.student import StudentProfile
from app.services.candidate_retrieval import score_candidates
from app.services.feed_filters import FeedFilter, Place, parse_place


def _opp(opp_id: str, location: str | None) -> Opportunity:
    return Opportunity(
        id=opp_id, title="Intern", organization="Acme", opportunity_type="internship",
        description="Role", source_url="https://example.com", location=location,
    )


def _filter(work_modes=(), locations=()) -> FeedFilter:
    return FeedFilter.from_preferences(
        CareerPreferences(work_modes=list(work_modes), preferred_locations=list(locations))
    )


@pytest.mark.parametrize("text,expected", [
    ("Reston, VA", Place(city="reston", state="VA")),
    ("Arlington, Virginia", Place(city="arlington", state="VA")),
    ("Virginia, United States", Place(state="VA")),
    ("Virginia", Place(state="VA")),
    ("NYC", Place(city="new york", state="NY")),
    ("Washington, DC", Place(city="washington", state="DC")),
    ("Remote in USA", Place(remote=True)),
    ("remote", Place(remote=True)),
    ("Toronto, ON, Canada", Place(city="toronto", abroad=True)),
    ("Multiple locations", Place(city="multiple locations")),
])
def test_parse_place(text, expected):
    assert parse_place(text) == expected


class TestLocations:
    def test_no_preferences_allow_everything(self):
        f = _filter()
        for loc in ("Seattle, WA", "Remote", None, "Toronto, ON, Canada"):
            assert f.allows(_opp("x", loc))

    def test_same_state_is_allowed_other_states_are_not(self):
        f = _filter(locations=["Arlington, VA"])
        assert f.allows(_opp("a", "Reston, VA"))
        assert not f.allows(_opp("b", "Seattle, WA"))
        assert not f.allows(_opp("c", "Toronto, ON, Canada"))

    def test_any_matching_place_in_a_multi_location_listing_is_enough(self):
        f = _filter(locations=["New York, NY"])
        assert f.allows(_opp("a", "San Francisco, CA | NYC"))

    def test_unreadable_or_missing_locations_are_kept(self):
        f = _filter(locations=["Arlington, VA"])
        assert f.allows(_opp("a", None))
        assert f.allows(_opp("b", "Multiple locations"))

    def test_remote_listings_pass_unless_work_modes_exclude_remote(self):
        assert _filter(locations=["Arlington, VA"]).allows(_opp("a", "Remote in USA"))
        assert not _filter(work_modes=["In-Person"], locations=["Arlington, VA"]).allows(
            _opp("a", "Remote in USA")
        )
        # "Remote" as a location counts as wanting remote work.
        assert _filter(work_modes=["In-Person"], locations=["Remote"]).allows(_opp("a", "Remote"))

    def test_city_match(self):
        f = _filter(locations=["Arlington, VA"])
        assert f.city_match(_opp("a", "Arlington, VA | Remote"))
        assert not f.city_match(_opp("b", "Reston, VA"))
        assert not f.city_match(_opp("c", "Arlington, TX"))


class TestWorkModes:
    def test_remote_only_drops_on_site_only_listings(self):
        f = _filter(work_modes=["Remote"])
        assert f.allows(_opp("a", "Remote"))
        assert f.allows(_opp("b", "Austin, TX | Remote"))
        assert not f.allows(_opp("c", "Austin, TX"))

    @pytest.mark.parametrize("modes", [["In-Person"], ["Hybrid"], ["In-Person", "Hybrid"]])
    def test_on_site_modes_drop_remote_only_listings(self, modes):
        f = _filter(work_modes=modes)
        assert not f.allows(_opp("a", "Remote in USA"))
        assert f.allows(_opp("b", "Austin, TX | Remote"))
        assert f.allows(_opp("c", "Austin, TX"))

    def test_all_modes_allow_everything(self):
        f = _filter(work_modes=["In-Person", "Hybrid", "Remote"])
        assert f.allows(_opp("a", "Remote"))
        assert f.allows(_opp("b", "Austin, TX"))


def test_score_candidates_filters_and_prefers_the_students_city():
    prefs = CareerPreferences(work_modes=["In-Person", "Hybrid"], preferred_locations=["Arlington, VA"])
    opps = [
        _opp("reston", "Reston, VA"),
        _opp("arlington", "Arlington, VA"),
        _opp("seattle", "Seattle, WA"),
        _opp("remote", "Remote"),
        _opp("unknown", None),
    ]
    result = score_candidates(StudentProfile(major="CS"), prefs, all_opportunities=opps)
    ids = [c.opportunity.id for c in result]
    assert set(ids) == {"reston", "arlington", "unknown"}
    assert ids[0] == "arlington"


def _typed(opp_id: str, opportunity_type: str, level: str | None = None) -> Opportunity:
    return Opportunity(
        id=opp_id, title="Role", organization="Acme", opportunity_type=opportunity_type,
        description="Role", source_url="https://example.com", level=level,
    )


class TestTypeAndLevel:
    @staticmethod
    def _filter(role_types=(), above=False, class_year="2029"):
        return FeedFilter.from_preferences(
            CareerPreferences(preferred_role_types=list(role_types), include_above_level=above),
            StudentProfile(class_year=class_year),
            today=date(2026, 12, 14),
        )

    def test_no_role_types_allow_every_type(self):
        f = self._filter()
        assert all(f.allows(_typed(t, t)) for t in ["internship", "job", "research", "scholarship", "program"])

    def test_role_types_limit_types(self):
        f = self._filter(role_types=["internship", "funding"])
        assert f.allows(_typed("a", "internship"))
        assert f.allows(_typed("b", "co-op"))
        assert f.allows(_typed("c", "grant"))
        assert not f.allows(_typed("d", "job"))
        assert not f.allows(_typed("e", "research"))

    def test_unknown_listing_types_are_kept(self):
        assert self._filter(role_types=["job"]).allows(_typed("a", "reu"))

    def test_levels_follow_graduation_year_and_toggle(self):
        junior = self._filter(class_year="2029")
        senior = self._filter(class_year="2027")
        above = self._filter(class_year="2029", above=True)
        assert junior.allows(_typed("s", "internship", "student"))
        assert not junior.allows(_typed("e", "job", "entry_level"))
        assert senior.allows(_typed("e", "job", "entry_level"))
        assert not senior.allows(_typed("x", "job", "experienced"))
        assert above.allows(_typed("x", "job", "experienced"))

    def test_unclassified_levels_and_unknown_graduation_year_hide_nothing_extra(self):
        assert self._filter(class_year="2029").allows(_typed("n", "job", None))
        assert self._filter(class_year="Junior").allows(_typed("e", "job", "entry_level"))

    def test_without_a_profile_levels_are_not_filtered(self):
        f = FeedFilter.from_preferences(CareerPreferences())
        assert f.allows(_typed("x", "job", "experienced"))

    def test_feed_hides_what_the_student_ruled_out(self):
        opps = [_typed("intern", "internship", "student"), _typed("senior", "job", "experienced"),
                _typed("grant", "grant", "student")]
        candidates = score_candidates(
            StudentProfile(class_year="2029"),
            CareerPreferences(preferred_role_types=["internship"]),
            all_opportunities=opps,
        )
        assert [c.opportunity.id for c in candidates] == ["intern"]
