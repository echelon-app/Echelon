"""End-to-end service and API tests for the recommendation orchestration pipeline."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.main import app
from app.models.opportunity import CareerTrackAffinity, Opportunity
from app.models.recommendation import (
    CareerPreferences,
    RecommendationResponseItem,
    RecommendationsResponse,
)
from app.models.student import StudentProfile
from app.services.recommendation_service import (
    RecommendationServiceError,
    get_recommendations,
)

client = TestClient(app)


def _make_sample_student(uid: str = "vt-student-1") -> StudentProfile:
    return StudentProfile(
        major="Computer Science",
        class_year="Junior",
        bio="Passionate about systems and distributed computing.",
        skills=["Python", "C++", "Linux", "Git"],
        interests=["Software Systems", "Open Source"],
        coursework=["Data Structures", "Operating Systems"],
        experience=["Undergraduate Research Assistant"],
    )


def _make_sample_prefs() -> CareerPreferences:
    return CareerPreferences(
        career_tracks=[CareerTrackAffinity(track="software_engineering", weight=0.9)],
        preferred_role_types=["internship"],
    )


def _make_sample_opp(opp_id: str, title: str, active: bool = True) -> Opportunity:
    return Opportunity(
        id=opp_id,
        title=title,
        organization="Virginia Tech CS",
        opportunity_type="internship",
        description=f"Great opportunity for {title}",
        source_url="https://cs.vt.edu",
        apply_url="https://cs.vt.edu/apply",
        active=active,
        skills=["Python", "Linux"],
        interests=["Software Systems"],
        career_tracks=[CareerTrackAffinity(track="software_engineering", weight=1.0)],
    )


@pytest.fixture(autouse=True)
def no_swipes():
    """No swipes recorded unless a test sets some."""
    with patch("app.services.postgres_service.get_swiped_opportunity_ids", return_value=set()) as m:
        yield m


@pytest.fixture(autouse=True)
def no_vectors():
    """Vector matching off unless a test opts in: the feed uses heuristic ranking."""
    with patch("app.services.recommendation_service._listing_similarities", return_value=None) as m:
        yield m


@pytest.fixture
def rerank_on(monkeypatch):
    """Enable the optional Gemini rerank path (off by default)."""
    monkeypatch.setattr("app.services.recommendation_service.settings.gemini_rerank_enabled", True)


class TestRecommendationServiceOrchestration:
    def test_full_pipeline_success(self, rerank_on):
        """Recommendation workflow correctly chains Postgres, heuristics, and Gemini."""
        student = _make_sample_student("user-abc")
        prefs = _make_sample_prefs()
        opp1 = _make_sample_opp("opp-1", "Systems Software Intern")
        opp2 = _make_sample_opp("opp-2", "Firmware Intern")

        mock_reranked = [
            RecommendationResponseItem(
                opportunity=opp1,
                score=95,
                match_reason="Matches your CS major, Linux skills, and systems interest.",
                eligibility_status="ELIGIBLE",
            )
        ]

        with (
            patch("app.services.postgres_service.get_student_profile", return_value=student),
            patch("app.services.postgres_service.get_career_preferences", return_value=prefs),
            patch(
                "app.services.postgres_service.get_active_opportunities",
                return_value=[opp1, opp2],
            ),
            patch("app.services.gemini_service.rerank_opportunities", return_value=mock_reranked),
        ):
            resp = get_recommendations("user-abc", limit=5)

        assert isinstance(resp, RecommendationsResponse)
        assert resp.student_id == "user-abc"
        assert len(resp.opportunities) == 1
        assert resp.opportunities[0].opportunity.id == "opp-1"
        assert resp.opportunities[0].score == 95
        assert resp.opportunities[0].eligibility_status in ("ELIGIBLE", "UNKNOWN")

    def test_missing_student_profile_raises(self):
        """When student profile does not exist in Postgres, raises RecommendationServiceError."""
        with patch("app.services.postgres_service.get_student_profile", return_value=None):
            with pytest.raises(RecommendationServiceError) as exc:
                get_recommendations("unknown-user")
            assert "Student profile not found" in str(exc.value)

    def test_missing_career_preferences_uses_defaults(self):
        """Missing career preferences smoothly falls back to empty defaults without error."""
        student = _make_sample_student("user-noprefs")
        opp = _make_sample_opp("opp-10", "Web Development Assistant")

        with (
            patch("app.services.postgres_service.get_student_profile", return_value=student),
            patch("app.services.postgres_service.get_career_preferences", return_value=None),
            patch(
                "app.services.postgres_service.get_active_opportunities",
                return_value=[opp],
            ),
            patch(
                "app.services.gemini_service.rerank_opportunities",
                return_value=[
                    RecommendationResponseItem(
                        opportunity=opp,
                        score=80,
                        match_reason="Good skill alignment.",
                        eligibility_status="ELIGIBLE",
                    )
                ],
            ),
        ):
            resp = get_recommendations("user-noprefs", limit=5)

        assert resp.student_id == "user-noprefs"
        assert len(resp.opportunities) == 1

    def test_no_active_candidates_returns_empty_list(self):
        """When no active opportunities exist, returns empty recommendation list immediately."""
        student = _make_sample_student("user-empty")
        prefs = _make_sample_prefs()

        with (
            patch("app.services.postgres_service.get_student_profile", return_value=student),
            patch("app.services.postgres_service.get_career_preferences", return_value=prefs),
            patch("app.services.postgres_service.get_active_opportunities", return_value=[]),
            patch("app.services.gemini_service.rerank_opportunities") as mock_gemini,
        ):
            resp = get_recommendations("user-empty", limit=10)

        assert resp.student_id == "user-empty"
        assert resp.opportunities == []
        mock_gemini.assert_not_called()


class TestRecommendationAPIRoute:
    def test_get_recommendations_endpoint(self, rerank_on):
        """GET /api/opportunities/recommendations derives UID from auth token."""
        student = _make_sample_student("firebase-uid-999")
        opp = _make_sample_opp("opp-endpoint", "AI Research Co-op")

        mock_user = {"uid": "firebase-uid-999", "email": "student@vt.edu"}
        app.dependency_overrides[get_current_user] = lambda: mock_user

        try:
            with (
                patch(
                    "app.services.postgres_service.get_student_profile",
                    return_value=student,
                ),
                patch(
                    "app.services.postgres_service.get_career_preferences",
                    return_value=CareerPreferences(),
                ),
                patch(
                    "app.services.postgres_service.get_active_opportunities",
                    return_value=[opp],
                ),
                patch(
                    "app.services.gemini_service.rerank_opportunities",
                    return_value=[
                        RecommendationResponseItem(
                            opportunity=opp,
                            score=92,
                            match_reason="Direct match for AI interest.",
                            eligibility_status="ELIGIBLE",
                        )
                    ],
                ),
            ):

                response = client.get(
                    "/api/opportunities/recommendations?limit=10",
                    headers={"Authorization": "Bearer mock-firebase-token"},
                )

            assert response.status_code == 200
            data = response.json()
            assert data["student_id"] == "firebase-uid-999"
            assert len(data["opportunities"]) == 1
            assert data["opportunities"][0]["opportunity"]["id"] == "opp-endpoint"
            assert data["opportunities"][0]["score"] == 92.0
            assert "match_reason" in data["opportunities"][0]
        finally:
            app.dependency_overrides.clear()

    def test_get_recommendations_missing_uid_returns_401(self):
        """GET /api/opportunities/recommendations rejects token missing uid."""
        with patch("app.api.deps.FirebaseService.verify_token", return_value={"email": "nouid@vt.edu"}):
            response = client.get(
                "/api/opportunities/recommendations",
                headers={"Authorization": "Bearer mock-firebase-token"},
            )
        assert response.status_code == 401

    def test_get_recommendations_sanitizes_errors(self):
        """GET /api/opportunities/recommendations returns sanitized 500 without leaking error details."""
        from app.services.recommendation_service import RecommendationServiceError

        mock_user = {"uid": "user-abc"}
        with (
            patch("app.api.deps.FirebaseService.verify_token", return_value=mock_user),
            patch("app.api.opportunities.fetch_recommendations", side_effect=RecommendationServiceError("Internal DB failure")),
        ):
            response = client.get(
                "/api/opportunities/recommendations",
                headers={"Authorization": "Bearer mock-token"},
            )
        assert response.status_code == 500
        assert "Failed to generate recommendations." in response.json()["detail"]
        assert "Internal DB failure" not in response.json()["detail"]


class TestDeterministicFeed:
    """Default path: no Gemini calls; scores and reasons come only from real profile matches."""

    def _run(self, student, prefs, opps):
        with (
            patch("app.services.postgres_service.get_student_profile", return_value=student),
            patch("app.services.postgres_service.get_career_preferences", return_value=prefs),
            patch("app.services.postgres_service.get_active_opportunities", return_value=opps),
            patch("app.services.gemini_service.rerank_opportunities") as mock_gemini,
        ):
            resp = get_recommendations("user-det", limit=10)
        mock_gemini.assert_not_called()
        return resp

    def test_reranking_is_off_by_default(self):
        from app.core.config import Settings

        assert Settings().gemini_rerank_enabled is False

    def test_explains_with_real_matches(self):
        opp = _make_sample_opp("opp-1", "Systems Intern").model_copy(
            update={"skills": ["Python", "Linux", "Kubernetes"]}
        )
        resp = self._run(_make_sample_student(), _make_sample_prefs(), [opp])

        item = resp.opportunities[0]
        assert item.match_reason == (
            "Fits your career focus: software engineering. "
            "Uses your skills: Python, Linux. "
            "Matches your interests: Software Systems."
        )
        assert item.matched_traits == ["career_tracks", "skills", "interests"]
        assert item.career_track_fit == ["software_engineering"]
        assert item.gaps == ["Kubernetes"]
        assert 0 < item.score <= 100

    def test_no_matches_gives_factual_fallback(self):
        opp = Opportunity(
            id="opp-x", title="Barista", organization="Campus Cafe", opportunity_type="job",
            description="Make coffee.", source_url="https://example.com",
        )
        resp = self._run(_make_sample_student(), CareerPreferences(), [opp])

        item = resp.opportunities[0]
        assert item.match_reason == "Open job at Campus Cafe."
        assert item.matched_traits == []
        assert item.career_track_fit == []

    def test_scores_follow_ranking_order(self):
        strong = _make_sample_opp("strong", "Systems Intern")
        weak = _make_sample_opp("weak", "Other Intern").model_copy(
            update={"skills": [], "interests": [], "career_tracks": []}
        )
        resp = self._run(_make_sample_student(), _make_sample_prefs(), [weak, strong])

        assert [i.opportunity.id for i in resp.opportunities] == ["strong", "weak"]
        assert resp.opportunities[0].score > resp.opportunities[1].score

    def test_display_score_is_monotonic_and_bounded(self):
        from app.services.recommendation_service import display_score

        scores = [display_score(x) for x in (0, 1, 3, 5, 8, 50)]
        assert scores == sorted(scores)
        assert scores[0] == 0 and scores[-1] == 97  # capped: never a perfect match


class TestSwipedExclusion:
    def _feed(self, opps, swiped):
        with (
            patch("app.services.postgres_service.get_student_profile", return_value=_make_sample_student()),
            patch("app.services.postgres_service.get_career_preferences", return_value=_make_sample_prefs()),
            patch("app.services.postgres_service.get_active_opportunities", return_value=opps),
            patch("app.services.postgres_service.get_swiped_opportunity_ids", return_value=swiped),
        ):
            return get_recommendations("user-swiped", limit=7)

    def test_swiped_listings_never_come_back(self):
        opps = [_make_sample_opp(f"opp-{i}", f"Intern {i}") for i in range(10)]
        resp = self._feed(opps, {"opp-0", "opp-3", "opp-7"})
        ids = {item.opportunity.id for item in resp.opportunities}
        assert len(ids) == 7
        assert ids.isdisjoint({"opp-0", "opp-3", "opp-7"})

    def test_everything_swiped_means_empty_feed(self):
        opps = [_make_sample_opp(f"opp-{i}", f"Intern {i}") for i in range(3)]
        assert self._feed(opps, {"opp-0", "opp-1", "opp-2"}).opportunities == []

    def test_swipe_lookup_failure_does_not_break_the_feed(self):
        opps = [_make_sample_opp("opp-1", "Intern")]
        with (
            patch("app.services.postgres_service.get_student_profile", return_value=_make_sample_student()),
            patch("app.services.postgres_service.get_career_preferences", return_value=None),
            patch("app.services.postgres_service.get_active_opportunities", return_value=opps),
            patch("app.services.postgres_service.get_swiped_opportunity_ids", side_effect=RuntimeError("db")),
        ):
            assert len(get_recommendations("user-x").opportunities) == 1
