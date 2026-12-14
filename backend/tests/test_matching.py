"""Tests for vector matching: embedded text, Gemini embedding calls, ranking and the feed."""

from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from google.genai import errors as genai_errors

from app.models.opportunity import CareerTrackAffinity, Opportunity
from app.models.recommendation import CareerPreferences
from app.models.student import StudentProfile
from app.services import candidate_retrieval, gemini_service, matching, recommendation_service


def _opp(opp_id="o1", **kw) -> Opportunity:
    fields = dict(
        id=opp_id, title="Machine Learning Intern", organization="Acme",
        opportunity_type="internship", description="Machine Learning Intern",
        source_url="https://example.com",
    )
    fields.update(kw)
    return Opportunity(**fields)


# ---------------------------------------------------------------------------
# matching.py
# ---------------------------------------------------------------------------


class TestEmbeddedText:
    def test_listing_text_includes_real_fields_and_skips_title_only_description(self):
        text = matching.opportunity_text(_opp(
            interests=["AI/ML/Data"], skills=["Python"], location="Remote",
            career_tracks=[CareerTrackAffinity(track="ai_ml", weight=1.0)],
        ))
        assert text == (
            "Machine Learning Intern at Acme. Type: internship. Category: AI/ML/Data. "
            "Career tracks: ai ml. Skills: Python. Location: Remote."
        )

    def test_listing_text_includes_a_real_description(self):
        text = matching.opportunity_text(_opp(description="Train recommendation models."))
        assert text.endswith("Train recommendation models.")

    def test_profile_text_is_empty_without_profile_data(self):
        assert matching.profile_text(StudentProfile()) == ""

    def test_profile_text(self):
        text = matching.profile_text(StudentProfile(major="Biology", skills=["PCR"], experience=["Clinic volunteer"]))
        assert text == "Student majoring in Biology. Skills: PCR. Experience: Clinic volunteer."

    def test_hash_is_stable_and_text_sensitive(self):
        assert matching.text_hash("a") == matching.text_hash("a")
        assert matching.text_hash("a") != matching.text_hash("b")


class TestSimilarityScore:
    def test_follows_the_anchors_and_clamps(self):
        assert matching.similarity_to_score(0.30) == 0
        assert matching.similarity_to_score(0.55) == 25
        assert matching.similarity_to_score(0.60) == 50
        assert matching.similarity_to_score(0.625) == 62
        assert matching.similarity_to_score(0.70) == 90
        assert matching.similarity_to_score(0.75) == 97
        assert matching.similarity_to_score(0.95) == 97

    def test_never_shows_a_perfect_match(self):
        """Top matches plus the heuristic nudge (at most +0.05) used to reach 100."""
        assert max(matching.similarity_to_score(x) for x in np.linspace(0.4, 1.0, 61)) == 97

    def test_measured_fits_read_as_strong_and_misfits_as_weak(self):
        assert matching.similarity_to_score(0.686) >= 85  # Accounting Intern for an accounting student
        assert matching.similarity_to_score(0.569) < 40   # best listing for a biology student, not a fit

    def test_is_monotonic(self):
        values = [matching.similarity_to_score(x) for x in np.linspace(0.4, 0.8, 41)]
        assert values == sorted(values)

    def test_normalize_keeps_zero_rows(self):
        out = matching.normalize(np.array([[3.0, 4.0], [0.0, 0.0]]))
        assert np.allclose(out, [[0.6, 0.8], [0.0, 0.0]])


# ---------------------------------------------------------------------------
# gemini_service.embed_texts
# ---------------------------------------------------------------------------


@pytest.fixture
def fake_client(mocker):
    mocker.patch(
        "app.services.gemini_service.settings.google_api_key",
        new=MagicMock(get_secret_value=lambda: "fake-key"),
    )
    mocker.patch("app.services.gemini_service.time.sleep")
    client = MagicMock()

    def embed_content(model, contents, config):
        resp = MagicMock()
        resp.embeddings = [MagicMock(values=[3.0, 4.0]) for _ in contents]
        return resp

    client.models.embed_content.side_effect = embed_content
    mocker.patch("app.services.gemini_service.genai.Client", return_value=client)
    return client


class TestEmbedTexts:
    def test_batches_and_normalizes(self, fake_client):
        vectors = gemini_service.embed_texts(["t"] * 250, gemini_service.EMBED_TASK_DOCUMENT)
        assert len(vectors) == 250
        assert [len(c.kwargs["contents"]) for c in fake_client.models.embed_content.call_args_list] == [100, 100, 50]
        assert vectors[0] == pytest.approx([0.6, 0.8])
        call = fake_client.models.embed_content.call_args
        assert call.kwargs["model"] == "gemini-embedding-001"
        assert call.kwargs["config"].task_type == "RETRIEVAL_DOCUMENT"
        assert call.kwargs["config"].output_dimensionality == 768

    def test_empty_input_makes_no_call(self, fake_client):
        assert gemini_service.embed_texts([], gemini_service.EMBED_TASK_QUERY) == []
        fake_client.models.embed_content.assert_not_called()

    def test_wrong_count_raises(self, fake_client):
        resp = MagicMock()
        resp.embeddings = [MagicMock(values=[1.0])]
        fake_client.models.embed_content.side_effect = None
        fake_client.models.embed_content.return_value = resp
        with pytest.raises(gemini_service.GeminiServiceError, match="Expected 2"):
            gemini_service.embed_texts(["a", "b"], gemini_service.EMBED_TASK_DOCUMENT)

    def test_daily_quota_raises_quota_error(self, fake_client):
        fake_client.models.embed_content.side_effect = genai_errors.ClientError(429, {"error": {
            "code": 429, "status": "RESOURCE_EXHAUSTED", "message": "q",
            "details": [{"@type": "type.googleapis.com/google.rpc.QuotaFailure",
                         "violations": [{"quotaId": "EmbedRequestsPerDayPerProject"}]}],
        }})
        with pytest.raises(gemini_service.GeminiQuotaExhaustedError):
            gemini_service.embed_texts(["a"], gemini_service.EMBED_TASK_DOCUMENT)

    def test_other_errors_become_service_errors(self, fake_client):
        fake_client.models.embed_content.side_effect = RuntimeError("network")
        with pytest.raises(gemini_service.GeminiServiceError):
            gemini_service.embed_texts(["a"], gemini_service.EMBED_TASK_DOCUMENT)


# ---------------------------------------------------------------------------
# Retrieval with similarities and the listing-vector cache
# ---------------------------------------------------------------------------


class TestVectorRanking:
    def test_ranks_by_similarity_and_puts_unembedded_last(self):
        opps = [_opp("low"), _opp("high"), _opp("none")]
        ranked = candidate_retrieval.score_candidates(
            StudentProfile(), CareerPreferences(), opps, similarities={"low": 0.55, "high": 0.66}
        )
        assert [c.opportunity.id for c in ranked] == ["high", "low", "none"]
        assert ranked[2].similarity is None

    def test_heuristic_nudge_is_capped(self):
        student = StudentProfile(skills=[f"s{i}" for i in range(20)])
        many = _opp("many", skills=[f"s{i}" for i in range(20)])
        plain = _opp("plain")
        ranked = candidate_retrieval.score_candidates(
            student, CareerPreferences(), [many, plain], similarities={"many": 0.60, "plain": 0.66}
        )
        # 20 skill matches nudge by at most 0.05, not enough to beat a 0.06 similarity gap.
        assert [c.opportunity.id for c in ranked] == ["plain", "many"]
        assert ranked[1].match_value == pytest.approx(0.65)


class TestListingVectorCache:
    @pytest.fixture(autouse=True)
    def fresh_cache(self):
        candidate_retrieval._listing_vectors.clear()
        yield
        candidate_retrieval._listing_vectors.clear()

    def test_reloads_only_when_version_changes(self):
        with (
            patch("app.services.postgres_service.get_opportunity_embeddings_version", return_value=(2, "t1")) as version,
            patch("app.services.postgres_service.get_active_opportunity_embeddings",
                  return_value=[("a", [1.0, 0.0]), ("b", [0.0, 2.0])]) as load,
        ):
            sims = candidate_retrieval.listing_similarities([1.0, 0.0], "m")
            candidate_retrieval.listing_similarities([1.0, 0.0], "m")
            assert load.call_count == 1
            version.return_value = (3, "t2")
            candidate_retrieval.listing_similarities([1.0, 0.0], "m")
            assert load.call_count == 2
        assert sims == pytest.approx({"a": 1.0, "b": 0.0})

    def test_no_vectors_or_wrong_size_gives_empty(self):
        with (
            patch("app.services.postgres_service.get_opportunity_embeddings_version", return_value=(0, None)),
            patch("app.services.postgres_service.get_active_opportunity_embeddings", return_value=[]),
        ):
            assert candidate_retrieval.listing_similarities([1.0, 0.0], "m") == {}
        candidate_retrieval._listing_vectors.clear()
        with (
            patch("app.services.postgres_service.get_opportunity_embeddings_version", return_value=(1, "t")),
            patch("app.services.postgres_service.get_active_opportunity_embeddings", return_value=[("a", [1.0, 0.0, 0.0])]),
        ):
            assert candidate_retrieval.listing_similarities([1.0, 0.0], "m") == {}


# ---------------------------------------------------------------------------
# Feed: student vector reuse, fallback and explanations
# ---------------------------------------------------------------------------


class TestStudentVector:
    profile = StudentProfile(major="Computer Science", skills=["Python"])

    def test_reuses_stored_vector_when_profile_unchanged(self):
        current = matching.text_hash(matching.profile_text(self.profile))
        with (
            patch("app.services.postgres_service.get_student_embedding", return_value=([1.0, 0.0], current)),
            patch("app.services.gemini_service.embed_texts") as embed,
            patch("app.services.candidate_retrieval.listing_similarities", return_value={"o1": 0.6}) as sims,
        ):
            result = recommendation_service._listing_similarities("uid", self.profile)
        embed.assert_not_called()
        sims.assert_called_once_with([1.0, 0.0], gemini_service.EMBEDDING_MODEL)
        assert result == {"o1": 0.6}

    def test_embeds_and_saves_when_profile_changed(self):
        with (
            patch("app.services.postgres_service.get_student_embedding", return_value=([1.0, 0.0], "old")),
            patch("app.services.gemini_service.embed_texts", return_value=[[0.0, 1.0]]) as embed,
            patch("app.services.postgres_service.save_student_embedding") as save,
            patch("app.services.candidate_retrieval.listing_similarities", return_value={"o1": 0.6}),
        ):
            recommendation_service._listing_similarities("uid", self.profile)
        assert embed.call_args.args[1] == "RETRIEVAL_QUERY"
        assert save.call_args.args[:3] == ("uid", [0.0, 1.0], gemini_service.EMBEDDING_MODEL)

    def test_falls_back_on_failure_or_empty_profile(self):
        with patch("app.services.postgres_service.get_student_embedding", side_effect=RuntimeError("db down")):
            assert recommendation_service._listing_similarities("uid", self.profile) is None
        assert recommendation_service._listing_similarities("uid", StudentProfile()) is None

    def test_no_embedded_listings_falls_back(self):
        current = matching.text_hash(matching.profile_text(self.profile))
        with (
            patch("app.services.postgres_service.get_student_embedding", return_value=([1.0], current)),
            patch("app.services.candidate_retrieval.listing_similarities", return_value={}),
        ):
            assert recommendation_service._listing_similarities("uid", self.profile) is None


class TestFeedWithVectors:
    def test_scores_and_explains_from_similarity(self):
        opps = [_opp("close"), _opp("far", title="Barista", description="Barista")]
        with (
            patch("app.services.postgres_service.get_student_profile", return_value=StudentProfile(major="CS")),
            patch("app.services.postgres_service.get_career_preferences", return_value=None),
            patch("app.services.postgres_service.get_active_opportunities", return_value=opps),
            patch("app.services.recommendation_service._listing_similarities",
                  return_value={"close": 0.66, "far": 0.52}),
            patch("app.services.postgres_service.get_swiped_opportunity_ids", return_value=set()),
            patch("app.services.gemini_service.rerank_opportunities") as rerank,
        ):
            resp = recommendation_service.get_recommendations("uid")
        rerank.assert_not_called()
        close, far = resp.opportunities
        assert (close.opportunity.id, far.opportunity.id) == ("close", "far")
        # Both are ELIGIBLE (+1 heuristic point = +0.01): 0.67 -> 81, 0.53 -> 15.
        assert close.score == 81 and far.score == 15
        assert close.match_reason == "Closely related to your background and interests."
        assert far.match_reason == "Open internship at Acme."


class TestCloselyRelatedReason:
    def _explain(self, opp):
        from app.services.candidate_retrieval import ScoredCandidate

        return recommendation_service.explain_candidate(
            ScoredCandidate(opportunity=opp, score=0.0, eligibility_status="ELIGIBLE", similarity=0.66)
        )

    def test_names_the_listings_main_career_track(self):
        opp = _opp("acct").model_copy(update={"career_tracks": [
            CareerTrackAffinity(track="finance_banking", weight=0.3),
            CareerTrackAffinity(track="accounting_audit", weight=0.7),
        ]})
        assert self._explain(opp).match_reason == "Closely related to your background: accounting, audit and tax."

    def test_unknown_track_is_humanized(self):
        opp = _opp("old").model_copy(update={"career_tracks": [CareerTrackAffinity(track="space_law", weight=1.0)]})
        assert self._explain(opp).match_reason == "Closely related to your background: space law."
