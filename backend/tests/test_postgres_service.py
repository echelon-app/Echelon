"""Tests for the Postgres persistence service.

Unit tests always run. Integration tests run only when ``TEST_DATABASE_URL`` points at a
throwaway Postgres database: they DROP and recreate its ``public`` schema. For example:

    docker run --rm -d --name echelon-test-db -e POSTGRES_PASSWORD=test -p 5433:5432 postgres:16-alpine
    TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres uv run pytest tests/test_postgres_service.py
"""

import os
from datetime import datetime, timezone

import psycopg
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.main import app
from app.models.opportunity import CareerTrackAffinity, Opportunity
from app.models.recommendation import CareerPreferences
from app.models.student import StudentProfile
from app.services import postgres_service
from app.services.postgres_service import PostgresServiceError

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


def _opportunity(opp_id: str = "opp-1", **overrides) -> Opportunity:
    fields = dict(
        id=opp_id,
        title="Undergraduate Research Assistant",
        organization="Virginia Tech",
        opportunity_type="research",
        description="Assist with lab experiments.",
        source_url="https://example.edu/listing",
        source_name="Test Source",
        skills=["Python", "Lab safety"],
        majors=["Biology"],
        career_tracks=[CareerTrackAffinity(track="research", weight=0.8)],
        location="Blacksburg, VA",
        deadline="2027-03-01",
        apply_url="https://example.edu/apply",
        first_seen_at=datetime(2026, 11, 1, tzinfo=timezone.utc),
    )
    fields.update(overrides)
    return Opportunity(**fields)


# ===========================================================================
# Unit tests (no database)
# ===========================================================================


class TestParseCareerTracks:
    def test_parses_dicts_and_bare_names(self):
        tracks = postgres_service._parse_career_tracks(
            [{"track": "data_science", "weight": 0.9}, "research"]
        )
        assert tracks == [
            CareerTrackAffinity(track="data_science", weight=0.9),
            CareerTrackAffinity(track="research", weight=0.5),
        ]

    def test_skips_invalid_items_and_non_lists(self):
        assert postgres_service._parse_career_tracks([{"weight": 1.0}]) == []
        assert postgres_service._parse_career_tracks(None) == []
        assert postgres_service._parse_career_tracks("research") == []


class TestRowToOpportunity:
    def test_null_columns_fall_back_to_model_defaults(self):
        row = {c: None for c in postgres_service._OPPORTUNITY_COLUMNS}
        row.update(
            id="opp-1", title="T", organization="O", opportunity_type="job",
            description="D", source_url="https://example.com", career_tracks=[],
        )
        opp = postgres_service._row_to_opportunity(row)
        assert opp.source_name == "Unknown"
        assert opp.active is True
        assert opp.skills == []
        assert opp.location is None

    def test_params_cover_every_column_and_wrap_career_tracks(self):
        params = postgres_service._opportunity_params(_opportunity())
        assert set(params) == set(postgres_service._OPPORTUNITY_COLUMNS)
        assert params["career_tracks"].obj == [{"track": "research", "weight": 0.8}]


class TestConfiguration:
    def test_missing_database_url_raises_service_error(self, monkeypatch):
        postgres_service.close_pool()
        monkeypatch.setattr(postgres_service.settings, "database_url", None)
        with pytest.raises(PostgresServiceError, match="DATABASE_URL"):
            postgres_service.get_student_profile("uid-1")
        with pytest.raises(PostgresServiceError, match="DATABASE_URL"):
            postgres_service.run_migrations()

    def test_migration_files_are_ordered_sql(self):
        names = [p.name for p in postgres_service._migration_files()]
        assert names[0] == "0001_initial.sql"
        assert names == sorted(names)

    def test_smoke_route_reports_error_without_database(self, monkeypatch):
        postgres_service.close_pool()
        monkeypatch.setattr(postgres_service.settings, "database_url", None)
        response = TestClient(app).get("/test/postgres")
        assert response.status_code == 200
        assert response.json()["status"] == "error"
        assert response.json()["provider"] == "postgres"


# ===========================================================================
# Integration tests (real Postgres)
# ===========================================================================

integration = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="set TEST_DATABASE_URL to run Postgres integration tests"
)


@pytest.fixture
def db(monkeypatch):
    """Point the service at a freshly wiped and migrated test database."""
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    postgres_service.close_pool()
    monkeypatch.setattr(postgres_service.settings, "database_url", SecretStr(TEST_DATABASE_URL))
    postgres_service.run_migrations()
    yield
    postgres_service.close_pool()


@integration
class TestMigrations:
    def test_second_run_applies_nothing(self, db):
        assert postgres_service.run_migrations() == []

    def test_connection_check_reports_version(self, db):
        assert postgres_service.check_connection()


@integration
class TestStudentProfiles:
    def test_missing_profile_returns_none(self, db):
        assert postgres_service.get_student_profile("nobody") is None

    def test_round_trip_and_update(self, db):
        profile = StudentProfile(
            major="Biology", class_year="Junior", skills=["PCR"], interests=["Genetics"],
            university="Virginia Tech", minor="Chemistry",
        )
        postgres_service.save_student_profile("uid-1", profile)
        assert postgres_service.get_student_profile("uid-1") == profile
        assert postgres_service.get_student_profile("uid-1").school == "vt"

        updated = profile.model_copy(update={"major": "Biochemistry", "skills": []})
        postgres_service.save_student_profile("uid-1", updated)
        assert postgres_service.get_student_profile("uid-1") == updated


@integration
class TestCareerPreferences:
    def test_missing_preferences_return_none(self, db):
        assert postgres_service.get_career_preferences("nobody") is None

    def test_round_trip_and_update(self, db):
        prefs = CareerPreferences(
            career_tracks=[CareerTrackAffinity(track="research", weight=0.7)],
            preferred_locations=["Remote"],
            work_modes=["Remote", "Hybrid"],
            preferred_role_types=["internship", "research"],
            include_above_level=True,
            career_goals="Grad school",
        )
        postgres_service.save_career_preferences("uid-1", prefs)
        assert postgres_service.get_career_preferences("uid-1") == prefs

        updated = prefs.model_copy(update={"career_goals": None, "preferred_locations": []})
        postgres_service.save_career_preferences("uid-1", updated)
        assert postgres_service.get_career_preferences("uid-1") == updated


@integration
class TestDeleteStudentData:
    def test_removes_only_that_students_rows(self, db):
        postgres_service.save_opportunity(_opportunity())
        for uid in ("uid-1", "uid-2"):
            postgres_service.save_student_profile(uid, StudentProfile(major="Biology"))
            postgres_service.save_career_preferences(uid, CareerPreferences(work_modes=["Remote"]))
            postgres_service.save_swipe(uid, "opp-1", "right")
            postgres_service.save_saved_opportunity(uid, "opp-1")

        postgres_service.delete_student_data("uid-1")
        postgres_service.delete_student_data("uid-1")  # nothing left: still fine

        assert postgres_service.get_student_profile("uid-1") is None
        assert postgres_service.get_career_preferences("uid-1") is None
        assert postgres_service.get_swiped_opportunity_ids("uid-1") == set()
        assert postgres_service.get_saved_opportunities("uid-1") == []
        assert postgres_service.get_student_profile("uid-2") is not None
        assert postgres_service.get_swiped_opportunity_ids("uid-2") == {"opp-1"}
        assert len(postgres_service.get_saved_opportunities("uid-2")) == 1
        assert postgres_service.get_opportunity("opp-1") is not None


@integration
class TestApplications:
    def test_apply_is_idempotent_and_keeps_the_match_saved(self, db):
        postgres_service.save_opportunity(_opportunity())
        first = postgres_service.record_application("uid-1", "opp-1")
        again = postgres_service.record_application("uid-1", "opp-1")
        assert first.status == "applied"
        assert again.applied_at == first.applied_at
        assert postgres_service.get_applications("uid-1") == [first]
        assert [o.id for o in postgres_service.get_saved_opportunities("uid-1")] == ["opp-1"]
        assert postgres_service.get_applications("uid-2") == []

    def test_removing_the_match_removes_the_application(self, db):
        postgres_service.save_opportunity(_opportunity())
        postgres_service.record_application("uid-1", "opp-1")
        postgres_service.remove_saved_opportunity("uid-1", "opp-1")
        assert postgres_service.get_applications("uid-1") == []
        assert postgres_service.get_saved_opportunities("uid-1") == []

    def test_account_deletion_removes_applications(self, db):
        postgres_service.save_opportunity(_opportunity())
        postgres_service.record_application("uid-1", "opp-1")
        postgres_service.delete_student_data("uid-1")
        assert postgres_service.get_applications("uid-1") == []


@integration
class TestOpportunities:
    def test_round_trip(self, db):
        opp = _opportunity()
        postgres_service.save_opportunity(opp)
        assert postgres_service.get_opportunity("opp-1") == opp
        assert postgres_service.get_opportunity("missing") is None

    def test_upsert_updates_fields_but_keeps_first_seen(self, db):
        postgres_service.save_opportunities([_opportunity()])
        later = datetime(2026, 12, 1, tzinfo=timezone.utc)
        postgres_service.upsert_opportunities(
            [_opportunity(title="Renamed", first_seen_at=later, last_seen_at=later)]
        )
        stored = postgres_service.get_opportunity("opp-1")
        assert stored.title == "Renamed"
        assert stored.last_seen_at == later
        assert stored.first_seen_at == datetime(2026, 11, 1, tzinfo=timezone.utc)

    def test_active_and_list_queries(self, db):
        postgres_service.save_opportunities(
            [_opportunity("a"), _opportunity("b", active=False), _opportunity("c")]
        )
        assert {o.id for o in postgres_service.get_active_opportunities()} == {"a", "c"}
        assert len(postgres_service.get_active_opportunities(limit=1)) == 1
        assert {o.id for o in postgres_service.list_opportunities()} == {"a", "b", "c"}

    def test_active_listings_newest_first_without_excluded(self, db):
        postgres_service.save_opportunities([
            _opportunity("old", first_seen_at=datetime(2026, 10, 1, tzinfo=timezone.utc)),
            _opportunity("new", first_seen_at=datetime(2026, 12, 1, tzinfo=timezone.utc)),
            _opportunity("mid", first_seen_at=datetime(2026, 11, 1, tzinfo=timezone.utc)),
            _opportunity("closed", active=False),
        ])
        assert [o.id for o in postgres_service.get_active_opportunities()] == ["new", "mid", "old"]
        assert [o.id for o in postgres_service.get_active_opportunities(exclude_ids={"mid"})] == ["new", "old"]
        assert [o.id for o in postgres_service.get_active_opportunities(limit=2)] == ["new", "mid"]

    def test_get_by_ids_returns_only_stored(self, db):
        postgres_service.save_opportunities([_opportunity("a"), _opportunity("b")])
        found = postgres_service.get_opportunities_by_ids(["a", "missing"])
        assert set(found) == {"a"}
        assert found["a"].career_tracks == [CareerTrackAffinity(track="research", weight=0.8)]
        assert postgres_service.get_opportunities_by_ids([]) == {}

    def test_level_round_trips_and_rejects_unknown_values(self, db):
        postgres_service.save_opportunities([_opportunity("a", level="entry_level"), _opportunity("b")])
        assert postgres_service.get_opportunity("a").level == "entry_level"
        assert postgres_service.get_opportunity("b").level is None
        with pytest.raises(Exception):
            postgres_service.save_opportunities([_opportunity("c", level="senior")])

    def test_deactivate_missing_touches_only_that_source_and_reactivates_on_save(self, db):
        postgres_service.save_opportunities([
            _opportunity("a", source_name="Board"),
            _opportunity("b", source_name="Board"),
            _opportunity("c", source_name="Other"),
        ])
        assert postgres_service.deactivate_missing_opportunities("Board", ["a"]) == 1
        assert {o.id for o in postgres_service.get_active_opportunities()} == {"a", "c"}
        assert postgres_service.deactivate_missing_opportunities("Board", ["a"]) == 0
        postgres_service.save_opportunities([_opportunity("b", source_name="Board")])
        assert {o.id for o in postgres_service.get_active_opportunities()} == {"a", "b", "c"}
        assert postgres_service.deactivate_missing_opportunities("Board", []) == 2

    def test_empty_batch_is_a_no_op(self, db):
        postgres_service.save_opportunities([])
        assert postgres_service.list_opportunities() == []


@integration
class TestSwipesAndSaved:
    def test_reswipe_overwrites_direction(self, db):
        postgres_service.save_opportunity(_opportunity())
        postgres_service.save_swipe("uid-1", "opp-1", "right")
        postgres_service.save_swipe("uid-1", "opp-1", "left")
        with psycopg.connect(TEST_DATABASE_URL) as conn:
            rows = conn.execute("SELECT direction FROM swipes").fetchall()
        assert rows == [("left",)]

    def test_swiped_ids_cover_both_directions_per_student(self, db):
        postgres_service.save_opportunities([_opportunity("a"), _opportunity("b"), _opportunity("c")])
        postgres_service.save_swipe("uid-1", "a", "right")
        postgres_service.save_swipe("uid-1", "b", "left")
        postgres_service.save_swipe("uid-2", "c", "right")
        assert postgres_service.get_swiped_opportunity_ids("uid-1") == {"a", "b"}
        assert postgres_service.get_swiped_opportunity_ids("uid-3") == set()

    def test_swipe_on_unknown_opportunity_raises(self, db):
        with pytest.raises(PostgresServiceError):
            postgres_service.save_swipe("uid-1", "missing", "right")

    def test_save_is_idempotent_ordered_and_removable(self, db):
        postgres_service.save_opportunities([_opportunity("a"), _opportunity("b")])
        postgres_service.save_saved_opportunity("uid-1", "a")
        postgres_service.save_saved_opportunity("uid-1", "b")
        postgres_service.save_saved_opportunity("uid-1", "a")
        assert [o.id for o in postgres_service.get_saved_opportunities("uid-1")] == ["b", "a"]
        assert postgres_service.get_saved_opportunities("uid-2") == []

        postgres_service.remove_saved_opportunity("uid-1", "b")
        postgres_service.remove_saved_opportunity("uid-1", "b")
        assert [o.id for o in postgres_service.get_saved_opportunities("uid-1")] == ["a"]


@integration
class TestEmbeddings:
    MODEL = "gemini-embedding-001"

    def test_listing_embeddings_round_trip_and_version(self, db):
        postgres_service.save_opportunities([_opportunity("a"), _opportunity("b"), _opportunity("off", active=False)])
        assert postgres_service.get_opportunity_embeddings_version(self.MODEL) == (0, None)

        postgres_service.save_opportunity_embeddings(
            [("a", [0.6, 0.8], "hash-a"), ("off", [1.0, 0.0], "hash-off")], self.MODEL
        )
        assert postgres_service.get_opportunity_embedding_hashes(["a", "b", "off"], self.MODEL) == {
            "a": "hash-a", "off": "hash-off",
        }
        assert postgres_service.get_opportunity_embedding_hashes(["a"], "other-model") == {}
        # Inactive listings are not served.
        rows = postgres_service.get_active_opportunity_embeddings(self.MODEL)
        assert [(i, [round(x, 4) for x in v]) for i, v in rows] == [("a", [0.6, 0.8])]

        count, first = postgres_service.get_opportunity_embeddings_version(self.MODEL)
        postgres_service.save_opportunity_embeddings([("b", [0.0, 1.0], "hash-b")], self.MODEL)
        count2, second = postgres_service.get_opportunity_embeddings_version(self.MODEL)
        assert (count, count2) == (1, 2) and second >= first

    def test_upserting_a_listing_keeps_its_embedding(self, db):
        postgres_service.save_opportunities([_opportunity("a")])
        postgres_service.save_opportunity_embeddings([("a", [1.0, 0.0], "h")], self.MODEL)
        postgres_service.save_opportunities([_opportunity("a", title="Renamed")])
        assert postgres_service.get_opportunity_embedding_hashes(["a"], self.MODEL) == {"a": "h"}

    def test_student_embedding_round_trip(self, db):
        assert postgres_service.get_student_embedding("uid-1", self.MODEL) is None
        postgres_service.save_student_profile("uid-1", StudentProfile(major="Biology"))
        postgres_service.save_student_embedding("uid-1", [0.6, 0.8], self.MODEL, "h1")
        vector, h = postgres_service.get_student_embedding("uid-1", self.MODEL)
        assert [round(x, 4) for x in vector] == [0.6, 0.8] and h == "h1"
        assert postgres_service.get_student_embedding("uid-1", "other-model") is None
        # Saving the profile again leaves the embedding; the hash check decides staleness.
        postgres_service.save_student_profile("uid-1", StudentProfile(major="Chemistry"))
        assert postgres_service.get_student_embedding("uid-1", self.MODEL)[1] == "h1"
